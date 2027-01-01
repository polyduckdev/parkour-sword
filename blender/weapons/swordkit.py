"""Shared kit: parametric high/low parts, node DSL, atlas packing, Cycles baking, glb export."""
import bpy, math, os, time
import numpy as np
from mathutils import Vector, Matrix
HERE = os.path.dirname(os.path.abspath(__file__))
TAU = 2 * math.pi

# ------------------------------------------------------------------ numpy noise
def _hash(ix, iy, iz, seed):
    h = (ix.astype(np.int64) * 374761393 + iy.astype(np.int64) * 668265263 + iz.astype(np.int64) * 2147483647 + seed * 974711) & 0xffffffff
    h = ((h ^ (h >> 13)) * 1274126177) & 0xffffffff
    h = ((h ^ (h >> 16)) * 2246822519) & 0xffffffff
    return ((h ^ (h >> 15)) & 0xffffff) / float(0xffffff)

def vnoise(P, seed=0):
    """value noise -1..1 on (...,3)"""
    P = np.asarray(P, float); i = np.floor(P); f = P - i; i = i.astype(np.int64)
    f = f * f * f * (f * (f * 6 - 15) + 10)
    r = 0
    for a in (0, 1):
        for b in (0, 1):
            for c in (0, 1):
                w = (f[..., 0] if a else 1 - f[..., 0]) * (f[..., 1] if b else 1 - f[..., 1]) * (f[..., 2] if c else 1 - f[..., 2])
                r = r + w * _hash(i[..., 0] + a, i[..., 1] + b, i[..., 2] + c, seed)
    return r * 2 - 1

def fbm(P, oct=3, seed=0):
    s = 0; a = 1.0; n = 0
    for o in range(oct):
        s = s + a * vnoise(np.asarray(P) * 2 ** o, seed + o * 17); n += a; a *= .5
    return s / n

def sstep(a, b, x):
    t = np.clip((np.asarray(x, float) - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)

def cells(P, cell, seed=0):
    """(F1, F2-F1, cell random) of jittered grid points, in cell units"""
    from scipy.spatial import cKDTree
    Q = P.reshape(-1, 3) / cell
    k = np.unique(np.floor(Q).astype(int), axis=0)
    o = np.stack(np.meshgrid(*[(-1, 0, 1)] * 3, indexing='ij'), -1).reshape(-1, 3)
    k = np.unique((k[:, None] + o[None]).reshape(-1, 3), axis=0)
    g = k + np.stack([_hash(k[:, 0], k[:, 1], k[:, 2], seed + q) for q in range(3)], -1)
    d, i = cKDTree(g).query(Q, k=2, workers=2)
    sh = P.shape[:-1]
    return d[:, 0].reshape(sh), (d[:, 1] - d[:, 0]).reshape(sh), _hash(k[:, 0], k[:, 1], k[:, 2], seed + 9)[i[:, 0]].reshape(sh)

def hammer(P, cell, seed=0):
    """planished hammer dents: 0 at the dent rims .. 1 in the middle"""
    return np.clip(cells(P, cell, seed)[1] * 1.3, 0, 1)

# ------------------------------------------------------------------ surfaces
def arc(P, axis):
    d = np.linalg.norm(np.diff(P, axis=axis), axis=-1)
    return np.concatenate([[0], np.cumsum(d.max(axis=1 - axis))])

def lathe(profile, p=2.0, smooth=False, center=None, axis='z', lob=None):
    """profile: list of (h, rx, ry[, p]). t is index space. axis z: section in x/y. axis x: disk facing +-X, axis y: bar along Y."""
    pr = np.array([tuple(q) + ((p,) if len(q) == 3 else ()) for q in profile], float); k = np.arange(len(pr))
    if smooth:
        from scipy.interpolate import PchipInterpolator
        ip = PchipInterpolator(k, pr); get = lambda t: ip(t)
    else:
        get = lambda t: np.stack([np.interp(t, k, pr[:, c]) for c in range(4)], -1)
    c0 = np.zeros(3) if center is None else np.array(center, float)
    def f(t, th):
        q = get(t); e = 2 / q[..., 3]; c, s = np.cos(th), np.sin(th)
        a = q[..., 1] * np.sign(c) * np.abs(c) ** e; b = q[..., 2] * np.sign(s) * np.abs(s) ** e
        if lob is not None: m = lob(q[..., 0], th); a = a * m; b = b * m
        h = q[..., 0]
        P = np.stack({'z': [a, b, h], 'x': [h, a, b], 'y': [a, h, b]}[axis], -1)
        return P + c0
    f.n = len(pr) - 1
    return f

def sweep(pts, prof, p=2.0, up=(1, 0, 0), res=400):
    """centre line through pts (cubic on chord length); prof(s in 0..1)->(ra, rb). ra along 'up'."""
    from scipy.interpolate import CubicSpline
    pts = np.array(pts, float); ch = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1) ** .7)]); ch /= ch[-1]
    S = np.linspace(0, 1, res)
    C = CubicSpline(ch, pts)(S) if len(pts) > 2 else pts[0] + S[:, None] * (pts[1] - pts[0])
    T = np.gradient(C, axis=0); T /= np.linalg.norm(T, axis=1)[:, None]
    L = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(C, axis=0), axis=1))]); L /= L[-1]
    A = np.zeros_like(C); a = np.array(up, float)
    for i in range(res):                       # parallel transport
        a = a - T[i] * a.dot(T[i]); a /= np.linalg.norm(a); A[i] = a
    B = np.cross(T, A)
    def f(t, th):
        it = lambda M: np.stack([np.interp(t, L, M[:, c]) for c in range(3)], -1)
        ra, rb = prof(t); c, s = np.cos(th), np.sin(th); e = 2 / p
        return it(C) + it(A) * (ra * np.sign(c) * np.abs(c) ** e)[..., None] + it(B) * (rb * np.sign(s) * np.abs(s) ** e)[..., None]
    f.n = 1; return f

def mesh_from(name, V, F3=None, F4=None, smooth=True):
    me = bpy.data.meshes.new(name)
    nq = 0 if F4 is None else len(F4); nt = 0 if F3 is None else len(F3)
    idx = np.concatenate([x.reshape(-1) for x in (F4, F3) if x is not None and len(x)]).astype(np.int32)
    me.vertices.add(len(V)); me.vertices.foreach_set('co', np.asarray(V, np.float32).ravel())
    me.loops.add(len(idx)); me.loops.foreach_set('vertex_index', idx)
    me.polygons.add(nq + nt)
    st = np.concatenate([np.arange(nq) * 4, nq * 4 + np.arange(nt) * 3]).astype(np.int32)
    me.polygons.foreach_set('loop_start', st)
    me.update(calc_edges=True); me.validate()
    if smooth: me.shade_smooth()
    ob = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(ob)
    return ob

def grid_normals(P):
    a = np.gradient(P, axis=0); b = np.roll(P, -1, 1) - np.roll(P, 1, 1)
    n = np.cross(b, a); l = np.linalg.norm(n, axis=-1, keepdims=True); return n / np.maximum(l, 1e-15)

def relief_masks(P, N, d, sig=.0008):
    """cavity (ccv) and raised-edge (cvx) masks, from the same displacement that makes the relief"""
    from scipy.ndimage import gaussian_filter1d as g1
    du = np.median(np.linalg.norm(np.diff(P, axis=0), axis=-1)); k = np.argmax(np.linalg.norm(P - P.mean(1, keepdims=True), axis=-1).mean(1)); dv = np.linalg.norm(np.diff(P[k], axis=0), axis=-1).mean()
    bl = lambda A, q: g1(g1(A, min(q * sig / du, 60), 0, mode='nearest'), min(q * sig / dv, 60), 1, mode='wrap')
    a = (d - bl(d, 1)) * 1000; b = (d - bl(d, 2.5)) * 1000
    body = np.stack([bl(P[..., i], 1) for i in range(3)], -1); e = np.clip(((P - body) * N).sum(-1) * 1000 - .16, 0, 1)
    return dict(cvx=np.clip(sstep(.02, .22, a) + sstep(.0, .22, e), 0, 1), ccv=np.clip(.6 * sstep(-.02, -.20, a) + .7 * sstep(-.05, -.42, b), 0, 1))

class Part:
    """Closed ring-grid part: rings along t, wrapped in theta, both ends closed by a pole (first/last ring collapse)."""
    def __init__(s, name, f, mat, low_t, low_th, nt=200, nth=128, disp=None, dens=1.0, fit=1.0, t_range=None, sharp_rings=()):
        s.name, s.mat, s.dens = name, mat, dens
        t0, t1 = t_range or (0, f.n)
        lt = np.array(low_t, float); th = np.linspace(0, TAU, low_th, endpoint=False) if np.isscalar(low_th) else np.radians(low_th)
        LP = f(*np.meshgrid(lt, th, indexing='ij'))
        c = LP.mean(1, keepdims=True); LP = c + (LP - c) * fit
        tt = np.linspace(t0, t1, 4000); A = arc(f(*np.meshgrid(tt, th, indexing='ij')), 0)
        tt = np.interp(np.linspace(0, A[-1], nt), A, tt); hh = np.linspace(0, TAU, nth, endpoint=False)
        T, H = np.meshgrid(tt, hh, indexing='ij'); HP = f(T, H); N = grid_normals(HP)
        if ((HP - HP.mean(1, keepdims=True)) * N).sum(-1).mean() < 0: N = -N
        s.att = {}
        if disp:
            d, s.att = disp(HP, N, T, H); d = np.broadcast_to(np.asarray(d, float), HP.shape[:2]); HP0 = HP; HP = HP + N * d[..., None]
            s.att.update(relief_masks(HP0, N, d))
        s.LP, s.HP = LP, HP
        per = np.linalg.norm(np.roll(LP, -1, 1) - LP, axis=-1); k = np.argmax(per.sum(1))
        al = arc(LP, 0); s.U = al / al[-1]; s.V = np.concatenate([[0], np.cumsum(per[k])]); s.V /= s.V[-1]
        s.size = (al[-1] * dens, per[k].sum() * dens)
        s.islands = [dict(i=(0, len(lt) - 1), j=(0, LP.shape[1]), size=s.size)]; s.sharp = []

    def build_high(s):
        P = s.HP; n, m = P.shape[:2]; ring = P[1:-1].reshape(-1, 3)
        V = np.concatenate([ring, P[0].mean(0)[None], P[-1].mean(0)[None]])
        i = np.arange(n - 3)[:, None] * m; j = np.arange(m)[None]; k = (j + 1) % m
        Q = np.stack([i + j, i + k, i + m + k, i + m + j], -1).reshape(-1, 4)
        a, b = len(ring), len(ring) + 1; j = np.arange(m); k = (j + 1) % m; l = (n - 3) * m
        T = np.concatenate([np.stack([np.full(m, a), k, j], -1), np.stack([np.full(m, b), l + j, l + k], -1)])
        ob = mesh_from('HI_' + s.name, V, T, Q); _outward(ob)
        for nm, A in s.att.items():
            A = np.broadcast_to(A, (n, m)); v = np.concatenate([A[1:-1].ravel(), [A[0].mean(), A[-1].mean()]])
            at = ob.data.attributes.new(nm, 'FLOAT', 'POINT'); at.data.foreach_set('value', v.astype(np.float32))
        ob.data.materials.append(s.mat); s.hi = ob; return ob

    def build_low(s, px):
        P = s.LP; n, m = P.shape[:2]; V = [tuple(P[0].mean(0))] + [tuple(q) for q in P[1:-1].reshape(-1, 3)] + [tuple(P[-1].mean(0))]
        vid = lambda i, j: 0 if i == 0 else (len(V) - 1 if i == n - 1 else 1 + (i - 1) * m + j % m)
        F, UV = [], []
        for isl in s.islands:
            i0, i1 = isl['i']; j0, j1 = isl['j']; x, y, w, h = isl['rect']
            U0, U1 = s.U[i0], s.U[i1]; V0, V1 = s.V[j0], s.V[j1]
            uv = lambda i, j: ((x + (s.U[i] - U0) / (U1 - U0) * w) / px, (y + (s.V[j] - V0) / (V1 - V0) * h) / px)
            for i in range(i0, i1):
                for j in range(j0, j1):
                    a, b, c, d = (i, j), (i, j + 1), (i + 1, j + 1), (i + 1, j)
                    mid = lambda i: tuple((np.array(uv(i, j)) + uv(i, j + 1)) / 2)
                    q = [(k, uv(*k)) for k in (a, b, c, d)]
                    if i == 0: tr = [((a, mid(i)), q[2], q[3])]
                    elif i + 1 == n - 1: tr = [(q[0], q[1], (c, mid(i + 1)))]
                    elif np.linalg.norm(P[i, j % m] - P[i + 1, (j + 1) % m]) <= np.linalg.norm(P[i, (j + 1) % m] - P[i + 1, j % m]) + 1e-9:
                        tr = [(q[0], q[1], q[2]), (q[0], q[2], q[3])]
                    else: tr = [(q[0], q[1], q[3]), (q[1], q[2], q[3])]
                    for t in tr:
                        F.append([vid(*e[0]) for e in t]); UV.append([e[1] for e in t])
        F = np.array(F); UV = np.array(UV); tv = np.array(V)[F]
        if np.einsum('ij,ij->i', tv[:, 0], np.cross(tv[:, 1], tv[:, 2])).sum() < 0: F = F[:, ::-1]; UV = UV[:, ::-1]
        ob = mesh_from('LO_' + s.name, V, F)
        assert len(ob.data.polygons) == len(F), (s.name, len(ob.data.polygons), len(F))
        ul = ob.data.uv_layers.new(name='UVMap'); ul.data.foreach_set('uv', UV.reshape(-1).astype(np.float32))
        hc = getattr(s, 'hardcap', '')          # caps that sit inside another part must not tilt the visible side normals
        if s.sharp or hc:
            sh = {tuple(sorted((vid(i, j), vid(i + 1, j)))) for j in s.sharp for i in range(n - 1)}
            for c, i in (('0', 1), ('1', n - 2)):
                if c in hc: sh |= {tuple(sorted((vid(i, j), vid(i, j + 1)))) for j in range(m)}
            at = ob.data.attributes.new('sharp_edge', 'BOOLEAN', 'EDGE')
            for e in ob.data.edges: at.data[e.index].value = tuple(sorted(e.vertices)) in sh
        s.lo = ob; return ob

def _outward(ob):
    me = ob.data; n = len(me.vertices); co = np.empty(n * 3, np.float32); me.vertices.foreach_get('co', co); co = co.reshape(-1, 3).astype(float); co -= co.mean(0)
    me.calc_loop_triangles(); t = np.empty(len(me.loop_triangles) * 3, np.int32); me.loop_triangles.foreach_get('vertices', t); t = co[t.reshape(-1, 3)]
    if np.einsum('ij,ij->i', t[:, 0], np.cross(t[:, 1], t[:, 2])).sum() < 0: me.flip_normals()

class Blade(Part):
    """yA(z), yB(z): the two outlines (A = -Y). X(eta, z): half thickness, eta 0 at A .. 1 at B."""
    def __init__(s, name, z0, z1, yA, yB, X, mat, low_z, low_eta, hi_eta, nz=1500, splits=(), spine=None, strip_h=240, disp=None):
        s.name, s.mat = name, mat; s.hardcap = '0'
        def rings(Z, E):
            Zg = np.repeat(Z[:, None], E.shape[1], 1); ya, yb = yA(Z)[:, None], yB(Z)[:, None]
            Y = ya + (yb - ya) * E; x = X(E, Zg)
            return np.concatenate([np.stack([x, Y, Zg], -1), np.stack([-x, Y, Zg], -1)[:, ::-1][:, 1:-1]], 1)
        lz = np.array(low_z, float); E = np.array([low_eta(z) for z in lz]); s.LP = rings(lz, E); k = E.shape[1]
        hz = np.unique(np.round(np.concatenate([np.linspace(z0, z1, nz), np.linspace(z1 - .05, z1, nz // 8 + 2)]), 6))
        HE = np.array([hi_eta(z) for z in hz]); K = HE.shape[1]; HP = rings(hz, HE)
        eta = np.concatenate([HE, HE[:, ::-1][:, 1:-1]], 1); side = np.ones_like(eta); side[:, K:] = -1; s.att = {}
        if disp: HP, s.att = disp(HP, eta, side, yA(hz)[:, None], yB(hz)[:, None])
        s.HP = HP; m = s.LP.shape[1]; al = arc(s.LP, 0); s.U = al / al[-1]
        r = np.argmax(np.abs(yB(lz) - yA(lz))); dv = np.linalg.norm(np.roll(s.LP[r], -1, 0) - s.LP[r], axis=-1); s.V = np.concatenate([[0], np.cumsum(dv)]); s.V /= s.V[-1]
        zi = [0] + [int(np.argmin(abs(lz - q))) for q in splits] + [len(lz) - 1]; c = k - 1
        js = [(0, c, strip_h), (c, m, strip_h)] if spine is None else [(0, spine, strip_h), (spine, m - spine, max(28, int(strip_h * .16))), (m - spine, m, strip_h)]
        s.islands = [dict(i=(zi[q], zi[q + 1]), j=(a, b), px=h) for a, b, h in js for q in range(len(zi) - 1)]
        s.sharp = [0, c] if spine is None else [0, spine, m - spine]

def pack(parts, px, pad=6):
    y = pad
    for isl in sorted([i for p in parts if isinstance(p, Blade) for i in p.islands], key=lambda i: -i['px']):
        h = isl['px'] * px // 2048; isl['rect'] = (pad, y, px - 2 * pad, h); y += h + pad * 2
    rest = sorted([i for p in parts if not isinstance(p, Blade) for i in p.islands], key=lambda i: -i['size'][1])
    def tryp(k, put=False):
        sh, Y = [], y                                  # shelves with columns stacked inside
        for r in rest:
            w, h = max(12, r['size'][0] * k), max(10, r['size'][1] * k); pos_ = None
            if w > px - 2 * pad: return False
            for q in sh:
                for c in q['c']:
                    if w <= c['w'] and c['y'] + h <= q['y'] + q['h']: pos_ = (c['x'], c['y'], w, h); c['y'] += h + 2 * pad; break
                if pos_: break
                if q['x'] + w <= px - pad and h <= q['h']:
                    q['c'].append(dict(x=q['x'], y=q['y'] + h + 2 * pad, w=w)); pos_ = (q['x'], q['y'], w, h); q['x'] += w + 2 * pad; break
            if not pos_:
                if Y + h > px - pad: return False
                sh.append(dict(y=Y, h=h, x=pad + w + 2 * pad, c=[dict(x=pad, y=Y + h + 2 * pad, w=w)])); pos_ = (pad, Y, w, h); Y += h + 2 * pad
            if put: r['rect'] = pos_
        return True
    lo = next(k for k in np.geomspace(20000, 50, 1500) if tryp(k))
    assert tryp(lo, True); print('atlas: blade rows end y=%d, hilt density %.0f px/m' % (y, lo))

# ------------------------------------------------------------------ node DSL
class G: nt = None
class S:
    def __init__(s, k): s.k = k
    def __add__(a, b): return M('ADD', a, b)
    __radd__ = __add__
    def __mul__(a, b): return M('MULTIPLY', a, b)
    __rmul__ = __mul__
    def __sub__(a, b): return M('SUBTRACT', a, b)
    def __rsub__(a, b): return M('SUBTRACT', b, a)
    def __truediv__(a, b): return M('DIVIDE', a, b)
    def __pow__(a, b): return M('POWER', a, b)
def _in(sock, v):
    if isinstance(v, S): G.nt.links.new(v.k, sock)
    elif isinstance(v, (tuple, list)) and len(v) == 3 and len(sock.default_value) == 4: sock.default_value = (*v, 1)
    else: sock.default_value = v
def M(op, *a, clamp=False):
    n = G.nt.nodes.new('ShaderNodeMath'); n.operation = op; n.use_clamp = clamp
    for i, v in enumerate(a): _in(n.inputs[i], v)
    return S(n.outputs[0])
def mx(a, b): return M('MAXIMUM', a, b)
def mn(a, b): return M('MINIMUM', a, b)
def sat(a): return M('ADD', a, 0.0, clamp=True)
def ss(a, b, x):
    """smoothstep 0->1 as x goes a->b (a>b allowed)"""
    n = G.nt.nodes.new('ShaderNodeMapRange'); n.interpolation_type = 'SMOOTHSTEP'; lo, hi = 0., 1.
    if a > b: a, b, lo, hi = b, a, 1., 0.
    for i, v in enumerate((x, a, b, lo, hi)): _in(n.inputs[i], v)
    return S(n.outputs[0])
def attr(nm): n = G.nt.nodes.new('ShaderNodeAttribute'); n.attribute_name = nm; return S(n.outputs[2])
def pos(sx=1, sy=1, sz=1, rot=(0, 0, 0)):
    t = G.nt.nodes.new('ShaderNodeTexCoord'); k = t.outputs['Object']
    if any(rot):
        r = G.nt.nodes.new('ShaderNodeVectorRotate'); r.rotation_type = 'EULER_XYZ'; r.inputs['Rotation'].default_value = rot; G.nt.links.new(k, r.inputs[0]); k = r.outputs[0]
    m = G.nt.nodes.new('ShaderNodeVectorMath'); m.operation = 'MULTIPLY'; G.nt.links.new(k, m.inputs[0]); m.inputs[1].default_value = (sx, sy, sz); return S(m.outputs[0])
def noise(v, scale=1., detail=2., rough=.5, dist=0.):
    n = G.nt.nodes.new('ShaderNodeTexNoise'); _in(n.inputs['Vector'], v)
    for k, q in (('Scale', scale), ('Detail', detail), ('Roughness', rough), ('Distortion', dist)): n.inputs[k].default_value = q
    return S(n.outputs[0])
def voro(v, scale=1., feature='F1'):
    n = G.nt.nodes.new('ShaderNodeTexVoronoi'); n.feature = feature; _in(n.inputs['Vector'], v); n.inputs['Scale'].default_value = scale; return S(n.outputs['Distance'])
def occ(d, inside=False): return 1. - attr('cvx' if inside else 'ccv') * .65
def occ_rays(d, inside=False, samples=8):
    n = G.nt.nodes.new('ShaderNodeAmbientOcclusion'); n.inside = inside; n.only_local = inside; n.samples = samples; n.inputs['Distance'].default_value = d; return S(n.outputs['AO'])
def cmix(f, a, b):
    n = G.nt.nodes.new('ShaderNodeMix'); n.data_type = 'RGBA'; n.clamp_factor = True
    i = [x for x in n.inputs if x.enabled]; _in(i[0], f); _in(i[1], a); _in(i[2], b); return S([o for o in n.outputs if o.enabled][0])
def fmix(f, a, b): return (b - a) * f + a
def cscale(c, f):
    n = G.nt.nodes.new('ShaderNodeVectorMath'); n.operation = 'SCALE'; _in(n.inputs[0], c); _in(n.inputs['Scale'], f); return S(n.outputs[0])
def rgb(a, b, c):
    n = G.nt.nodes.new('ShaderNodeCombineXYZ')
    for i, v in enumerate((a, b, c)): _in(n.inputs[i], v)
    return S(n.outputs[0])
def blend(f, A, B): return dict(c=cmix(f, A['c'], B['c']), **{k: fmix(f, A[k], B[k]) for k in 'rmh'})

def material(name, fn, ao_dist=.03):
    """fn() -> dict(c colour, r rough, m metal, h height in metres)"""
    mt = bpy.data.materials.new(name); mt.use_nodes = True; G.nt = mt.node_tree; G.nt.nodes.clear(); d = fn(); N = G.nt.nodes
    bp = N.new('ShaderNodeBsdfPrincipled'); _in(bp.inputs['Base Color'], d['c']); r = mn(mx(d['r'], .08), 1.)
    _in(bp.inputs['Roughness'], r); _in(bp.inputs['Metallic'], d['m'])
    b = N.new('ShaderNodeBump'); _in(b.inputs['Height'], d['h']); b.inputs['Distance'].default_value = 1.; b.inputs['Strength'].default_value = 1.
    if 'Filter Width' in b.inputs: b.inputs['Filter Width'].default_value = 1.
    G.nt.links.new(b.outputs[0], bp.inputs['Normal'])
    ec, eo = N.new('ShaderNodeEmission'), N.new('ShaderNodeEmission'); _in(ec.inputs[0], d['c']); _in(eo.inputs[0], rgb(occ_rays(ao_dist), r, d['m']))
    out = N.new('ShaderNodeOutputMaterial'); out.name = 'OUT'; bp.name, ec.name, eo.name = 'BSDF', 'ECOL', 'EORM'
    G.nt.links.new(bp.outputs[0], out.inputs[0]); return mt
def route(mt, src): nt = mt.node_tree; nt.links.new(nt.nodes[src].outputs[0], nt.nodes['OUT'].inputs[0])

# ------------------------------------------------------------------ bake
def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene; sc.render.engine = 'CYCLES'; sc.cycles.device = 'CPU'; sc.render.threads_mode = 'FIXED'; sc.render.threads = 2
    sc.world = bpy.data.worlds.new('W'); return sc

def dilate(img, mask, n=14):
    img = img.copy(); mask = mask.copy()
    for _ in range(n):
        if mask.all(): break
        acc = np.zeros_like(img); cnt = np.zeros(mask.shape, np.float32)
        for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0), (1, 1), (1, -1), (-1, 1), (-1, -1)):
            sm = np.roll(mask, (dy, dx), (0, 1)); cnt += sm; acc += np.roll(img, (dy, dx), (0, 1)) * sm[..., None]
        new = (~mask) & (cnt > 0); img[new] = acc[new] / cnt[new][:, None]; mask |= new
    return img, mask

def bake(name, parts, px, ext=.0035, maxd=.0075, spp=(4, 6, 4), groups=None):
    """Each low part only sees its own high part for ray hits; all high parts cast occlusion."""
    sc = bpy.context.scene; res = {}
    tgt = bpy.data.materials.new('BAKE_TARGET'); tgt.use_nodes = True; node = tgt.node_tree.nodes.new('ShaderNodeTexImage'); tgt.node_tree.nodes.active = node
    for p in parts: p.lo.data.materials.clear(); p.lo.data.materials.append(tgt); p.lo.hide_render = True
    bk = sc.render.bake; bk.use_selected_to_active = True; bk.use_cage = False; bk.margin = 0; bk.use_clear = False
    bk.normal_space = 'TANGENT'; bk.normal_r, bk.normal_g, bk.normal_b = 'POS_X', 'POS_Y', 'POS_Z'
    mats = {p.mat.name: p.mat for p in parts}.values()
    for key, src, typ, n in (('col', 'ECOL', 'EMIT', spp[0]), ('orm', 'EORM', 'EMIT', spp[1]), ('nrm', 'BSDF', 'NORMAL', spp[2])):
        t = time.time(); im = bpy.data.images.new(name + '_' + key, px, px, alpha=True, float_buffer=True); im.colorspace_settings.name = 'Non-Color'
        im.pixels.foreach_set(np.zeros(px * px * 4, np.float32)); node.image = im; sc.cycles.samples = n
        for m in mats: route(m, src)
        for p in parts:
            for q in parts: q.hi.hide_render = q is not p; q.lo.hide_render = key != 'orm' and q is not p      # low-poly neighbours act as occluders
            bpy.ops.object.select_all(action='DESELECT'); p.hi.select_set(True); p.lo.hide_render = False; p.lo.select_set(True); bpy.context.view_layer.objects.active = p.lo
            bk.cage_extrusion = getattr(p, 'ext', ext); bk.max_ray_distance = getattr(p, 'maxd', maxd)
            t1 = time.time(); bpy.ops.object.bake(type=typ); p.lo.hide_render = True; print('    ', key, p.name, '%.1fs' % (time.time() - t1), flush=True)
        a = np.empty(px * px * 4, np.float32); im.pixels.foreach_get(a); res[key] = a.reshape(px, px, 4); bpy.data.images.remove(im); print('  bake', key, '%.0fs' % (time.time() - t), flush=True)
    for m in mats: route(m, 'BSDF')
    for q in parts: q.hi.hide_render = False
    return res

def srgb(x): x = np.clip(x, 0, 1); return np.where(x <= .0031308, x * 12.92, 1.055 * x ** (1 / 2.4) - .055)

def finish(name, res, px, uvmask, q=(93, 92), nrm_png=True):
    from PIL import Image
    rs = np.random.RandomState(1); out = {}; d = f'{HERE}/tex'
    for k in ('col', 'orm', 'nrm'):
        a = res[k]; m = a[..., 3] > .5
        if k == 'nrm': m &= a[..., 2] > .05
        print('  %s uncovered texels inside islands: %.3f%%' % (k, 100 * (uvmask & ~m).sum() / max(1, uvmask.sum())))
        c, mm = dilate(a[..., :3], m, 24)
        if k == 'nrm':
            v = c * 2 - 1; v /= np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-6); c = v * .5 + .5; c[~mm] = (.5, .5, 1)
        else: c[~mm] = c[m].mean(0)
        if k == 'col': c = srgb(c)
        im = Image.fromarray(np.clip(c * 255 + .5, 0, 255).astype(np.uint8)[::-1].copy())
        if k == 'nrm' and nrm_png: fn = f'{d}/{name}_normal.png'; im.save(fn, optimize=True)
        else: fn = f'{d}/{name}_{dict(col="basecolor", orm="orm", nrm="normal")[k]}.jpg'; im.save(fn, quality=dict(col=q[0], orm=q[1], nrm=97)[k], subsampling=0)
        out[k] = fn; print('   ', os.path.basename(fn), os.path.getsize(fn) // 1024, 'KB')
    return out

def contact_dirt(res, amt=.75):
    """grime where the baked occlusion is strong (joints between parts, deep grooves)"""
    ao = res['orm'][..., 0]; k = (sstep(.62, .25, ao) * amt * (res['orm'][..., 3] > .5))[..., None].astype(np.float32)
    res['col'][..., :3] = res['col'][..., :3] * (1 - k) + k * np.array([.030, .021, .014], np.float32); res['orm'][..., 1:2] += k * .25; res['orm'][..., 2:3] *= 1 - .6 * k

def uv_mask(parts, px):
    m = np.zeros((px, px), bool)
    for p in parts:
        for i in p.islands: x, y, w, h = i['rect']; m[int(y + 1):int(y + h - 1), int(x + 1):int(x + w - 1)] = True
    return m

def game_material(name, tex):
    mt = bpy.data.materials.new(name); mt.use_nodes = True; nt = mt.node_tree; nt.nodes.clear(); N, L = nt.nodes, nt.links; mt.use_backface_culling = True
    bp = N.new('ShaderNodeBsdfPrincipled'); o = N.new('ShaderNodeOutputMaterial'); L.new(bp.outputs[0], o.inputs[0])
    def img(f, cs): n = N.new('ShaderNodeTexImage'); n.image = bpy.data.images.load(f); n.image.colorspace_settings.name = cs; return n
    L.new(img(tex['col'], 'sRGB').outputs[0], bp.inputs['Base Color'])
    s = N.new('ShaderNodeSeparateColor'); L.new(img(tex['orm'], 'Non-Color').outputs[0], s.inputs[0]); L.new(s.outputs[1], bp.inputs['Roughness']); L.new(s.outputs[2], bp.inputs['Metallic'])
    nm = N.new('ShaderNodeNormalMap'); L.new(img(tex['nrm'], 'Non-Color').outputs[0], nm.inputs['Color']); L.new(nm.outputs[0], bp.inputs['Normal'])
    g = bpy.data.node_groups.get('glTF Material Output') or bpy.data.node_groups.new('glTF Material Output', 'ShaderNodeTree')
    if not len(g.interface.items_tree): g.interface.new_socket('Occlusion', in_out='INPUT', socket_type='NodeSocketFloat')
    gn = N.new('ShaderNodeGroup'); gn.node_tree = g; L.new(s.outputs[0], gn.inputs[0]); return mt

# ------------------------------------------------------------------ preview
def studio(strength=1.0):
    sc = bpy.context.scene; w = sc.world; w.use_nodes = True; G.nt = w.node_tree; G.nt.nodes.clear(); N = G.nt.nodes
    tc = N.new('ShaderNodeTexCoord'); sp = N.new('ShaderNodeSeparateXYZ'); G.nt.links.new(tc.outputs['Generated'], sp.inputs[0]); z = S(sp.outputs[2]); gen = S(tc.outputs['Generated'])
    sky = cmix(ss(0, .7, z), (.62, .68, .74), (.16, .28, .52)); cl = ss(.5, .68, noise(gen, 2.2, 5, .55)); sky = cmix(cl * ss(.02, .2, z), sky, (.95, .95, .95))
    gr = cmix(noise(gen, 6, 4), (.05, .045, .04), (.17, .15, .12)); trees = ss(.0, .05, z - (noise(gen, 5, 5) - .42) * .5)
    c = cmix(ss(-.02, .0, z), gr, cmix(trees, (.03, .035, .025), sky))
    bg = N.new('ShaderNodeBackground'); _in(bg.inputs[0], c); bg.inputs[1].default_value = strength; o = N.new('ShaderNodeOutputWorld'); G.nt.links.new(bg.outputs[0], o.inputs[0])
    s = bpy.data.objects.new('SUN', bpy.data.lights.new('SUN', 'SUN')); s.data.energy = 3.2; s.data.angle = .02; s.data.color = (1, .94, .85); s.rotation_euler = (math.radians(48), math.radians(8), math.radians(55)); sc.collection.objects.link(s)
    c = bpy.data.objects.new('CAM', bpy.data.cameras.new('CAM')); sc.collection.objects.link(c); sc.camera = c; c.data.clip_start = .005
    try: sc.view_settings.view_transform = 'AgX'; sc.view_settings.look = 'AgX - Medium High Contrast'
    except Exception as e: print('view', e)

def shot(path, cam, tgt, lens=60, res=(720, 720), spp=32, roll=0.):
    sc = bpy.context.scene; c = bpy.data.objects['CAM']; c.location = cam; c.data.lens = lens
    q = (Vector(tgt) - Vector(cam)).to_track_quat('-Z', 'Y'); c.rotation_euler = (q.to_matrix() @ Matrix.Rotation(roll, 3, 'Z')).to_euler()
    sc.render.resolution_x, sc.render.resolution_y = res; sc.cycles.samples = spp; sc.cycles.use_denoising = True; sc.cycles.max_bounces = 4
    sc.render.filepath = path; sc.render.image_settings.file_format = 'PNG'; bpy.ops.render.render(write_still=True); return path
