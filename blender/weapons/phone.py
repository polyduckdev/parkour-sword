"""Flip phone: high-poly relief -> baked low-poly glb.   python3 phone.py [--px 2048] [--fast] [--noexport]
Blender axes: +Z towards the hinge, keypad side faces -Y (glTF: +Y hinge, +Z keypad side)."""
import sys
sys.path.insert(0, __file__.rsplit('/', 1)[0])
from swordkit import *
from swordkit import _in
from mats import scratches
from mathutils.geometry import delaunay_2d_cdt
from mathutils.bvhtree import BVHTree
from PIL import Image, ImageDraw, ImageFont
OUT = '/home/claude/game/assets/models/phone.glb'
AX = (.0, -.0076, .0475)                                  # hinge axis
FONT = '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'

def sdr(x, z, cx, cz, hx, hz, r):
    """signed distance to rounded rect, negative inside"""
    qx, qz = np.abs(x - cx) - hx + r, np.abs(z - cz) - hz + r
    return np.hypot(np.maximum(qx, 0), np.maximum(qz, 0)) + np.minimum(np.maximum(qx, qz), 0) - r
def groove(d, w): return np.exp(-(d / w) ** 2)
def loop_rect(cx, cz, hx, hz, c):                         # octagon = chamfered rect
    return [(cx - hx + c, cz - hz), (cx + hx - c, cz - hz), (cx + hx, cz - hz + c), (cx + hx, cz + hz - c), (cx + hx - c, cz + hz), (cx - hx + c, cz + hz), (cx - hx, cz + hz - c), (cx - hx, cz - hz + c)]
def loop_circ(cx, cz, r, n=14, a0=0.): return [(cx + r * math.cos(a0 + TAU * i / n), cz + r * math.sin(a0 + TAU * i / n)) for i in range(n)]

def outline(hx, z0, z1, rc, inset, n_c):
    """rounded rect outline (x,z), counter-clockwise, n_c points per corner"""
    r = max(rc - inset, 1e-5); P = []
    for cx, cz, a in ((hx - rc, z0 + rc, -90), (hx - rc, z1 - rc, 0), (-hx + rc, z1 - rc, 90), (-hx + rc, z0 + rc, 180)):
        for t in np.radians(np.linspace(a, a + 90, n_c)): P.append((cx + r * math.cos(t), cz + r * math.sin(t)))
    return np.array(P)

class Body:
    """Rounded slab with relief on front (-Y), back (+Y) and side wall."""
    def __init__(s, name, mat, hx, z0, z1, rc, yF, yB, eF, eB, front, back, side, loops_f, loops_b, rects, nc=5, res=.00011):
        s.name, s.mat = name, mat; s.g = (hx, z0, z1, rc, yF, yB, eF, eB); s.front, s.back, s.side, s.lf, s.lb = front, back, side, loops_f, loops_b; s.rects = rects; s.nc = nc; s.res = res
        s.islands = [dict(rect=r) for r in rects]; s.ext, s.maxd = .0012, .0030
    def sheet(s, sign):
        from scipy.ndimage import gaussian_filter
        hx, z0, z1, rc, yF, yB, eF, eB = s.g; e = eF if sign < 0 else eB; y0 = yF if sign < 0 else yB; fn = s.front if sign < 0 else s.back
        def ax(a, b): L = b - a; n = int(L / s.res); m = np.linspace(a, b, n); k = (1 - np.cos(np.linspace(0, math.pi / 2, 14))) * e; return np.unique(np.concatenate([a + k, m[(m > a + e) & (m < b - e)], b - k]))
        zz = ax(z0, z1); xu = ax(-hx, hx) / hx; dz = np.maximum(np.maximum(z0 + rc - zz, zz - (z1 - rc)), 0); w = hx - rc + np.sqrt(np.maximum(rc ** 2 - dz ** 2, 0)); w = np.maximum(w, hx - rc)
        X = xu[None] * w[:, None]; Z = np.repeat(zz[:, None], len(xu), 1); d = np.maximum(-sdr(X, Z, 0, (z0 + z1) / 2, hx, (z1 - z0) / 2, rc), 0)
        f = e - np.sqrt(np.maximum(e ** 2 - np.maximum(e - d, 0) ** 2, 0)); h, att = fn(X, Z); h = h * sstep(0, e, d); Y = y0 - sign * f + sign * h
        q = .0007 / s.res; a = (h - gaussian_filter(h, q)) * 1000; b = (h - gaussian_filter(h, 2.5 * q)) * 1000
        att = {k: np.broadcast_to(v, X.shape) for k, v in att.items()}; att['ccv'] = np.clip(.6 * sstep(-.02, -.18, a) + .6 * sstep(-.05, -.4, b), 0, 1)
        att['cvx'] = np.clip(sstep(.03, .22, a) + sstep(e * 1.0, e * .45, d), 0, 1)
        n, m = X.shape; i = np.arange(n - 1)[:, None] * m; j = np.arange(m - 1)[None]; Q = np.stack([i + j, i + j + 1, i + m + j + 1, i + m + j], -1).reshape(-1, 4)
        return np.stack([X, Y, Z], -1).reshape(-1, 3), (Q if sign < 0 else Q[:, ::-1]), {k: v.ravel() for k, v in att.items()}
    def sides(s):
        hx, z0, z1, rc, yF, yB, eF, eB = s.g; P = outline(hx, z0, z1, rc, 0, 40); P = np.concatenate([P, P[:1]]); L = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(P, axis=0).T))]); n = int(L[-1] / (s.res * 1.6)); t = np.linspace(0, L[-1], n, endpoint=False)
        C = np.stack([np.interp(t, L, P[:, 0]), np.interp(t, L, P[:, 1])], -1); T = np.roll(C, -1, 0) - np.roll(C, 1, 0); N = np.stack([T[:, 1], -T[:, 0]], -1); N /= np.linalg.norm(N, axis=1)[:, None]; m = 90; y = np.linspace(yF + eF, yB - eB, m)
        X, Yg = np.repeat(C[:, None, 0], m, 1), np.repeat(y[None], n, 0); Z = np.repeat(C[:, None, 1], m, 1); h, att = s.side(X, Yg, Z, N[:, None]); fade = sstep(0, .0004, Yg - y[0]) * sstep(0, .0004, y[-1] - Yg); h = h * fade
        V = np.stack([X + N[:, None, 0] * h, Yg, Z + N[:, None, 1] * h], -1).reshape(-1, 3); i = np.arange(n)[:, None]; j = np.arange(m - 1)[None]; k = (i + 1) % n
        Q = np.stack([i * m + j, i * m + j + 1, k * m + j + 1, k * m + j], -1).reshape(-1, 4); att = {a: np.broadcast_to(v, X.shape).ravel() for a, v in att.items()}; att.setdefault('ccv', np.zeros(n * m)); att['cvx'] = np.zeros(n * m)
        a, b, c = V[Q[0][0]], V[Q[0][1]], V[Q[0][2]]
        if np.cross(b - a, c - b)[[0, 2]].dot(N[0]) < 0: Q = Q[:, ::-1]
        return V, Q, att
    def build_high(s):
        S_ = [s.sheet(-1), s.sheet(1), s.sides()]; o = 0; V, Q = [], []; keys = set(k for q in S_ for k in q[2]); A = {k: [] for k in keys}
        for v, q, a in S_: V.append(v); Q.append(q + o); o += len(v); [A[k].append(a.get(k, np.zeros(len(v)))) for k in keys]
        ob = mesh_from('HI_' + s.name, np.concatenate(V), None, np.concatenate(Q))
        for k in keys: at = ob.data.attributes.new(k, 'FLOAT', 'POINT'); at.data.foreach_set('value', np.concatenate(A[k]).astype(np.float32))
        ob.data.materials.append(s.mat); s.hi = ob; return ob
    def build_low(s, px):
        hx, z0, z1, rc, yF, yB, eF, eB = s.g; nc = s.nc; N = nc * 4; V, F, UV = [], [], []; k = .29
        rings = []
        for ins, y in ((eF, yF), (k * eF, yF + k * eF), (0, yF + eF), (0, yB - eB), (k * eB, yB - k * eB), (eB, yB)):
            rings.append(len(V)); V += [(x, y, z) for x, z in outline(hx, z0, z1, rc, ins, nc)]
        def planar(rect, flip):
            x, y, w, h = rect
            return lambda v: ((x + ((v[0] if not flip else -v[0]) + hx) / (2 * hx) * w) / px, (y + (v[2] - z0) / (z1 - z0) * h) / px)
        pf, pb = planar(s.rects[0], False), planar(s.rects[1], True)
        def add(t, uv, front=None):
            F.append(t); UV.append([uv(V[i]) for i in t])
        for loops, r0, r1, y0, sg, uv in ((s.lf, rings[0], rings[1], yF, -1, pf), (s.lb, rings[5], rings[4], yB, 1, pb)):
            pts = [(V[r0 + i][0], V[r0 + i][2]) for i in range(N)]; idx = [r0 + i for i in range(N)]; ed = [(i, (i + 1) % N) for i in range(N)]
            for lp, h in loops:
                o = len(pts); pts += lp; n = len(lp); ed += [(o + i, o + (i + 1) % n) for i in range(n)]
                for (x, z) in lp: idx.append(len(V)); V.append((x, y0 + sg * h, z))
            vo, _, fo, ov, _, _ = delaunay_2d_cdt([Vector(p) for p in pts], ed, [], 0, 1e-7); assert len(vo) == len(pts), (len(vo), len(pts)); mp = [idx[o[0]] for o in ov]
            for f in fo:
                f = [mp[i] for i in f]; a, b, c = (np.array(V[i])[[0, 2]] for i in f); cr = np.cross(b - a, c - b) if False else (b - a)[0] * (c - b)[1] - (b - a)[1] * (c - b)[0]
                if cr * -sg < 0: f = f[::-1]                                  # front (-Y): ccw in x,z
                add(f, uv)
            for i in range(N):
                j = (i + 1) % N; q = [(r1 + i, r1 + j, r0 + j), (r1 + i, r0 + j, r0 + i)]
                for t in q: add(list(t) if sg < 0 else list(t)[::-1], uv)
        # side strip: perimeter along v
        P = outline(hx, z0, z1, rc, 0, nc); L = np.concatenate([[0], np.cumsum(np.hypot(*(np.roll(P, -1, 0) - P).T))]); L /= L[-1]; ys = [yF + k * eF, yF + eF, yB - eB, yB - k * eB]; x, y, w, h = s.rects[2]
        for a in range(4 - 1):
            for i in range(N):
                j = (i + 1) % N; R = lambda r, i_, l: (rings[1 + r] + i_, ((x + (ys[r] - ys[0]) / (ys[3] - ys[0]) * w) / px, (y + L[l] * h) / px))
                q = [R(a, i, i), R(a + 1, i, i), R(a + 1, j, i + 1), R(a, j, i + 1)]
                for t in ((q[0], q[1], q[2]), (q[0], q[2], q[3])): t = t[::-1]; F.append([e[0] for e in t]); UV.append([e[1] for e in t])
        F = np.array(F); UV = np.array(UV); ob = mesh_from('LO_' + s.name, np.array(V), F); assert len(ob.data.polygons) == len(F); me = ob.data; ul = me.uv_layers.new(name='UVMap'); ul.data.foreach_set('uv', UV.reshape(-1).astype(np.float32))
        import bmesh
        bm = bmesh.new(); bm.from_mesh(me); bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        if bm.calc_volume(signed=True) < 0: bmesh.ops.reverse_faces(bm, faces=bm.faces)
        bad = [e for e in bm.edges if not e.is_manifold or not e.is_contiguous]; print('  ', s.name, 'non-manifold/contiguous edges', len(bad), 'volume', bm.calc_volume(signed=True)); bm.to_mesh(me); bm.free(); weight(ob); s.lo = ob; return ob

def weight(ob):
    m = ob.modifiers.new('wn', 'WEIGHTED_NORMAL'); m.mode = 'FACE_AREA'; m.weight = 100; m.thresh = .01; bpy.context.view_layer.objects.active = ob; bpy.ops.object.modifier_apply(modifier='wn')

# ------------------------------------------------------------------ layout
NUM = [((c - 1) * .0150, .0000 - r * .0095) for r in range(4) for c in range(3)]; NK = (.0063, .0036)
SOFT = [(-.0164, .0325), (.0164, .0325)]; CALL = [(-.0164, .0160), (.0164, .0160)]; SK = (.0052, .0029); CLR = [(0., .0092)]; CK = (.0050, .0025); DP = (0., .0243)
KEYS = [(p, NK) for p in NUM] + [(p, SK) for p in SOFT + CALL] + [(p, CK) for p in CLR]
KH = .00065
def front_base(x, z):
    h = np.zeros_like(x); key = np.zeros_like(x); pan = sdr(x, z, 0, .0012, .0228, .0370, .0050); panel = sstep(.0001, -.0001, pan); h -= .00025 * panel; h -= .00022 * groove(pan, .00022)
    for (cx, cz), (a, b) in KEYS:
        d = sdr(x, z, cx, cz, a, b, .0016); h = np.where(d < .0006, -.00025 - .00035 * sstep(.0006, .0002, d), h); on = sstep(.00003, -.00030, d); pil = .00016 * np.clip(-d / .0030, 0, 1) ** .6; h = h + on * (KH + .0006 - .00016 + pil - 0); key = np.maximum(key, sstep(.00002, -.00006, d))
    r = np.hypot(x - DP[0], z - DP[1]); ring = np.maximum(r - .0104, .0050 - r); h = np.where((ring < .0006), -.00025 - .00035 * sstep(.0006, .0002, ring), h); on = sstep(.00003, -.00032, ring); h = h + on * (KH + .0006 - .00022 * np.clip((r - .0077) / .0027, -1, 1) ** 2)
    okd = r - .0042; h = np.where(r < .0050, -.0006, h); o2 = sstep(.00003, -.0003, okd); h = h + o2 * (KH + .0005 - .00025 * (1 - (r / .0042) ** 2).clip(0, 1)); chrome = sstep(.00003, -.00003, ring)
    for i in (-1, 0, 1): h -= .0010 * sstep(.00055, .00035, np.hypot(x - i * .0022, z + .0418))                                   # microphone holes
    return h, dict(dark=panel, key=np.maximum(key, sstep(0, -.0001, okd)), chrome=chrome, img=np.maximum(np.maximum(key, chrome), sstep(0, -.0001, okd)))
def back_base(x, z):
    door = np.abs(sdr(x, z, 0, -.0120, .0205, .0300, .0045)); h = -.00040 * groove(door, .00018)
    for i in range(5): h = h + .00030 * groove(z - .0125 + i * .0013, .0003) * sstep(.0075, .0070, np.abs(x))                       # door grip ridges
    for sx in (-1, 1):
        for zc in (-.0435, .0290): r = np.hypot(x - sx * .0185, z - zc); h = h - .0009 * sstep(.0020, .0018, r) + .0004 * sstep(.0014, .0012, r) * (1 - sstep(.0004, .0002, np.minimum(np.abs(x - sx * .0185), np.abs(z - zc))) * sstep(.0012, .0010, r))
    sl = 0
    for i in range(5): sl = np.maximum(sl, sstep(.0001, -.0001, sdr(x, z, -.0060 + i * .0030, .0270, .00055, .0034, .0005)))
    return h - .0009 * sl, dict(dark=sl)
def side_base(x, y, z, N):
    left = N[..., 0] < -.9; d = sdr(y, z, .0008, .0135, .0021, .0085, .0018); h = left * (.00055 * sstep(0, -.0004, d) - .0003 * groove(d - .0001, .00016) - .00035 * groove(z - .0135, .0005) * (d < 0))
    bot = N[..., 1] < -.9; p = sdr(x, y, 0, .0005, .0062, .0017, .0006); port = bot * sstep(.0001, -.0001, p); h = h - .0012 * port; h = h - .00022 * groove(y - .0002, .00012) * (1 - left * (d < .001)) * (1 - (bot * (p < .0005)))      # shell parting line
    return h, dict(dark=np.maximum(port, left * sstep(.0001, -.0001, d)), ccv=np.clip(port + .7 * groove(y - .0002, .00018), 0, 1))
LZ0, LZ1, SCZ = .0063, .0880, .0480; WIN = (.0190, .0250); WD = .0009
def front_lid(x, z):
    pan = sdr(x, z, 0, SCZ - .0005, .0222, .0305, .0045); panel = sstep(.0001, -.0001, pan); h = -.00018 * groove(pan, .0002); w = sdr(x, z, 0, SCZ, *WIN, .0008); h = h - WD * sstep(.00005, -.0003, w)
    e = sdr(x, z, 0, .0825, .0062, .0011, .0011); h = h - .0007 * sstep(.0001, -.0003, e); mesh = sstep(.00032, .0002, np.hypot((x / .0009 + .5) % 1 - .5, (z / .0009 + .33) % 1 - .5) * .0009) * (e < -.0002); h = h - .0005 * mesh
    for sx in (-1, 1): r = np.hypot(x - sx * .0195, z - .0825); h = h + .00040 * np.sqrt(np.clip(1 - (r / .0016) ** 2, 0, 1)) - .0002 * groove(r - .0018, .0002)
    rub = sum(sstep(.0017, .0016, np.hypot(x - sx * .0195, z - .0825)) for sx in (-1, 1))
    return h, dict(dark=np.clip(np.maximum(panel, (e < 0) * 1.) + rub, 0, 1), rubber=rub, gloss=panel * (1 - sstep(0, -.0002, w)))
OD = (.0135, .0088); OZ = .0530; CAM = (0., .0765)
def back_lid(x, z):
    w = sdr(x, z, 0, OZ, *OD, .0030); h = -.00035 * groove(w - .0002, .0002) + .00025 * sstep(0, -.0008, w) ; fr = np.abs(sdr(x, z, 0, .0480, .0200, .0355, .0080)); h = h - .00035 * groove(fr, .0002) * (w > .001)
    r = np.hypot(x - CAM[0], z - CAM[1]); h = np.where(r < .0062, -.00030 * groove(r - .0057, .0003), h); rim = sstep(.0054, .0050, r) * sstep(.0031, .0035, r); h = h + .0009 * np.sqrt(np.clip(1 - ((r - .0043) / .0011) ** 2, 0, 1)) - .0009 * sstep(.0034, .0031, r) + .0006 * np.sqrt(np.clip(1 - (r / .0021) ** 2, 0, 1)) * (r < .0021)
    l = np.hypot(x - .0110, z - .0765); h = h - .0003 * sstep(.0016, .0014, l) + .0003 * np.sqrt(np.clip(1 - (l / .0011) ** 2, 0, 1)); hole = 0
    for i in range(-3, 4):
        for j in range(3): hole = np.maximum(hole, sstep(.00058, .00040, np.hypot(x - i * .0022 - (j % 2) * .0011, z - .0230 - j * .0019)))
    return h - .0009 * hole, dict(dark=np.maximum(hole, sstep(.0034, .0032, r) * (r > .0021)), chrome=np.clip(rim, 0, 1), gloss=np.maximum(sstep(.0001, -.0001, w), (r < .0021) * 1.), img=sstep(0, -.0010, w), led=sstep(.0012, .0011, l))
def side_lid(x, y, z, N): k = groove(y - .0042, .00012); return -.00022 * k, dict(ccv=np.clip(.7 * groove(y - .0042, .00018), 0, 1))

def legends(fn, px_mm=40):
    """R dark ink, G green, B red; plane x -25..25 mm, z -50..+50 mm"""
    W, H = 50 * px_mm, 100 * px_mm; im = Image.new('RGB', (W, H)); D = ImageDraw.Draw(im); X = lambda x: (x * 1000 + 25) * px_mm; Y = lambda z: (50 - z * 1000) * px_mm
    f = lambda mm: ImageFont.truetype(FONT, int(mm * px_mm)); t = lambda x, z, s, mm, c=(255, 0, 0): D.text((X(x), Y(z)), s, font=f(mm), fill=c, anchor='mm')
    if fn == 'base':
        for (x, z), (n, a) in zip(NUM, [('1', 'oo'), ('2', 'ABC'), ('3', 'DEF'), ('4', 'GHI'), ('5', 'JKL'), ('6', 'MNO'), ('7', 'PQRS'), ('8', 'TUV'), ('9', 'WXYZ'), ('*', ''), ('0', '+'), ('#', '')]):
            if a == 'oo': t(x - .0024, z, n, 4.4); [D.ellipse([X(x + .0016 + q) - .55 * px_mm, Y(z) - .55 * px_mm, X(x + .0016 + q) + .55 * px_mm, Y(z) + .55 * px_mm], outline=(255, 0, 0), width=int(.25 * px_mm)) for q in (0, .0018)]; D.line([X(x + .0016), Y(z - .0005), X(x + .0034), Y(z - .0005)], fill=(255, 0, 0), width=int(.25 * px_mm))
            elif a: t(x - .0030, z, n, 4.4); t(x + .0021, z, a, 1.9 if len(a) < 4 else 1.65)
            else: t(x, z - (.0010 if n == '*' else 0), n, 5.2 if n == '*' else 4.2)
        for x, z in SOFT: D.rounded_rectangle([X(x - .0018), Y(z + .00035), X(x + .0018), Y(z - .00035)], radius=.3 * px_mm, fill=(255, 0, 0))
        for (x, z), c, rot in ((CALL[0], (0, 255, 0), -35), (CALL[1], (0, 0, 255), 0)):          # handset glyph
            g = Image.new('RGB', (8 * px_mm, 8 * px_mm)); q = ImageDraw.Draw(g); m = 4 * px_mm; u = px_mm; q.arc([m - 2.2 * u, m - 1.2 * u, m + 2.2 * u, m + 3.2 * u], 200, 340, fill=c, width=int(.9 * u)); q.rounded_rectangle([m - 2.5 * u, m - .1 * u, m - 1.2 * u, m + 1.1 * u], .25 * u, fill=c); q.rounded_rectangle([m + 1.2 * u, m - .1 * u, m + 2.5 * u, m + 1.1 * u], .25 * u, fill=c)
            g = g.rotate(-rot); im.paste(g, (int(X(x) - m), int(Y(z) - m)), g.convert('L').point(lambda v: 255 if v > 20 else 0))
        t(0, CLR[0][1], 'C', 3.0); cx, cz = DP
        for a in range(4): an = a * math.pi / 2; P = [(.0087, 0), (.0073, .0012), (.0073, -.0012)]; D.polygon([(X(cx + p * math.cos(an) - q * math.sin(an)), Y(cz + p * math.sin(an) + q * math.cos(an))) for p, q in P], fill=(255, 0, 0))
        t(cx, cz, 'OK', 2.2)
    else:                                                          # small outer LCD, x mirrored because it is seen from behind
        zc = -(OZ - .05); t(0, zc + .0008, '12:45', 6.6); t(-.0068, zc + .0062, 'FR 01', 2.0); D.rectangle([X(.0070), Y(zc + .0069), X(.0102), Y(zc + .0055)], outline=(255, 0, 0), width=int(.22 * px_mm)); D.rectangle([X(.0074), Y(zc + .0066), X(.0093), Y(zc + .0058)], fill=(255, 0, 0))
        for i in range(4): D.rectangle([X(-.0016 + i * .0011), Y(zc + .0055 + .00035 * (i + 1)), X(-.0016 + i * .0011 + .0006), Y(zc + .0055)], fill=(255, 0, 0))
        im = im.transpose(Image.FLIP_TOP_BOTTOM)      # mirrored (seen from behind) + turned 180 deg: upright when the phone is closed
    p = f'{HERE}/tmp/legend_{fn}.png'; im.save(p); return p

def plastic(img=None, zoff=0., lcd=False, gun=False):
    def fn():
        n = noise(pos(), 900, 3, .6); cl = noise(pos(), 60, 4, .6); fl = noise(pos(), 5200, 1); ccv, cvx = attr('ccv'), attr('cvx'); dark, key, chrome, gloss, led, rub = (attr(k) for k in ('dark', 'key', 'chrome', 'gloss', 'led', 'rubber')); sc = scr2(4, 3); sc2 = scr2(2, 9)
        wear = sat(cvx * ss(.44, .60, cl + (n - .5) * .35) * 1.2); orange = (noise(pos(), 2600, 2) - .5)
        # silver paint over dark plastic
        c = cscale((.36, .37, .39) if not gun else (.20, .205, .22), .88 + fl * .22 + (cl - .5) * .25); c = cmix(sc * .55, c, (.56, .57, .58)); c = cmix(wear * .9, c, (.055, .055, .058)); S_ = dict(c=c, r=.36 + (n - .5) * .16 + sc * .12 + wear * .2 + (cl - .5) * .18, m=.75 - wear * .75, h=orange * 2.5e-6 - sc * 7e-6 - wear * 1.2e-5)
        c = cscale((.020, .021, .024), .8 + cl * .5); c = cmix(sc * .30, c, (.11, .11, .115)); B = dict(c=c, r=.46 + (n - .5) * .22 + sc * .1, m=S0(0.), h=(noise(pos(), 3600, 2) - .5) * 1.6e-5 - sc * 6e-6)
        pol = ss(.45, .7, noise(pos(), 130, 3)); K = dict(c=cscale((.30, .31, .325), .85 + cl * .3), r=.42 - pol * .14 + (n - .5) * .12, m=S0(.15), h=(n - .5) * 3e-6)
        R = blend(dark, S_, B); R = blend(rub, R, dict(c=(.018, .018, .018), r=S0(.85), m=S0(0.), h=n * 1e-5))
        R = blend(key, R, K); Cc = dict(c=cscale((.55, .56, .57), .9 + cl * .2), r=.20 + (n - .5) * .15 + sc2 * .15, m=S0(1.), h=sc2 * -6e-6); R = blend(chrome, R, Cc)
        gl = dict(c=cmix(attr('img') * (1. if lcd else 0.), (.010, .012, .013), (.13, .15, .115)), r=.10 + sc2 * .25 + ss(.5, .8, cl) * .12, m=S0(0.), h=sc2 * -4e-6); R = blend(gloss, R, gl); R = blend(led, R, dict(c=(.75, .74, .66), r=S0(.25), m=S0(0.), h=S0(0.)))
        if img:
            t = G.nt.nodes.new('ShaderNodeTexImage'); t.image = bpy.data.images.load(img); t.image.colorspace_settings.name = 'Non-Color'; t.extension = 'CLIP'; sp = G.nt.nodes.new('ShaderNodeSeparateXYZ'); G.nt.links.new(pos().k, sp.inputs[0]); G.nt.links.new(rgb(S(sp.outputs[0]) * 20. + .5, (S(sp.outputs[2]) - zoff) * 10. + .5, 0.).k, t.inputs[0])
            q = G.nt.nodes.new('ShaderNodeSeparateColor'); G.nt.links.new(t.outputs[0], q.inputs[0]); m = attr('img'); rub_ = 1. - ss(.60, .78, noise(pos(), 520, 3, .65)) * .55
            for i, col in enumerate(((.012, .012, .014), (.02, .26, .05), (.42, .018, .014))): R['c'] = cmix(S(q.outputs[i]) * m * (rub_ if not lcd else .85), R['c'], col)
            R['h'] = R['h'] - S(q.outputs[0]) * m * (0. if lcd else 2.2e-5)
        R['c'] = cmix(ccv * (.45 + cl * .6), R['c'], (.014, .012, .010)); R['r'] = R['r'] + ccv * .25; R['m'] = R['m'] * (1. - ccv * .7); return R
    return fn
def S0(v): n = G.nt.nodes.new('ShaderNodeValue'); n.outputs[0].default_value = v; return S(n.outputs[0])
def scr2(n, seed):
    """hairline scratches in the x/z plane"""
    from mats import G_shift
    out = None
    for i in range(n):
        v = G_shift(pos(330 * (1 + .3 * i), 30, 20 + 9 * i, rot=(0, (-1) ** i * (.35 + .5 * ((i * .618 + seed * .37) % 1)) * 1.3, 0)), seed + 1.7 * i); q = ss(.011, .003, M('ABSOLUTE', noise(v, 1, 0) - .5)) * ss(.54, .64, noise(G_shift(pos(75, 75, 75), seed * 3.1 + i), 1, 2)); out = q if out is None else mx(out, q)
    return out

def knuckle(name, mat, x0, x1, web, rect, R=.0055):
    """barrel + web, outline in (dy, dz) around the hinge axis"""
    from scipy.spatial import ConvexHull
    def hull(n): a = np.linspace(0, TAU, n, endpoint=False); P = np.concatenate([np.stack([R * np.cos(a), R * np.sin(a)], -1), np.array(web)]); return P[ConvexHull(P).vertices]
    H = hull(400); C = np.concatenate([H, H[:1]]); L = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(C, axis=0).T))]); per = L[-1]; L /= per
    xs, sc = np.array([x0, x0, x0 + .0005, x1 - .0005, x1, x1]), np.array([0, .91, 1, 1, .91, 0]); k = np.arange(6)
    def f(t, th): q = th / TAU % 1; s = np.interp(t, k, sc); return np.stack([np.interp(t, k, xs), np.interp(q, L, C[:, 0]) * s, np.interp(q, L, C[:, 1]) * s], -1)
    f.n = 5; h = hull(14); h = np.concatenate([h]); th = np.sort([np.interp(0, [0, 1], [0, 1]) + L[np.argmin(np.hypot(*(H - p).T))] * 360 for p in h])
    def d(P, N, t, a): k = groove(P[..., 0] - (x0 + .0013), .00014) + groove(P[..., 0] - (x1 - .0013), .00014); return -.00025 * k + .000006 * fbm(P * 900, 2), dict(cav=k)
    p = Part(name, f, mat, range(6), th, 160, 420, d); p.islands[0]['rect'] = rect; p.ext, p.maxd = .0010, .0025; p.hardcap = '01'; return p

def main(px, fast, export):
    reset(); t0 = time.time(); k = 11.2 * px / 2048; P = 6 * px / 2048
    mb = material('phone_base', plastic(legends('base')), .010); ml = material('phone_lid', plastic(legends('lid'), zoff=.05, lcd=True), .010); mk = material('phone_hinge', plastic(gun=True), .010)
    fw, bh, lh = 50 * k, 88.7 * k, 81.7 * k; x2 = fw + 3 * P; sx = px / 2048
    lf = [l for (c, (a, b)) in KEYS for l in ((loop_rect(*c, a, b, .0010), -.0003), (loop_rect(*c, a - .00032, b - .00032, .0010), KH + .0001))]
    lf += [(loop_circ(*DP, .0104, 20), -.0003), (loop_circ(*DP, .0101, 20), KH), (loop_circ(*DP, .0053, 14), KH), (loop_circ(*DP, .0046, 14), -.0003), (loop_circ(*DP, .0039, 12), KH - .0001)]
    base = Body('base', mb, .0250, -.0475, .0412, .0070, -.0070, .0070, .0011, .0022, front_base, back_base, side_base, lf, [], [(P, P, fw, bh), (P, bh + 3 * P, fw, bh), (2 * fw + 5 * P, P, 150 * sx, px - 2 * P)])
    cw = [(loop_circ(*CAM, .0054, 18), 0), (loop_circ(*CAM, .0043, 18), .0009), (loop_circ(*CAM, .0031, 14), 0.)]
    lid = Body('lid', ml, .0245, LZ0, LZ1, .0075, .0006, .0093, .0010, .0022, front_lid, back_lid, side_lid, [(loop_rect(0, SCZ, WIN[0], WIN[1], .0004), 0), (loop_rect(0, SCZ, WIN[0] - .0003, WIN[1] - .0003, .0004), -WD)], cw, [(x2, P, fw * .98, lh), (x2, bh + 3 * P, fw * .98, lh), (2 * fw + 7 * P + 150 * sx, P, 110 * sx, px - 2 * P)])
    X = 2 * fw + 9 * P + 260 * sx; w = [(.0008, -.0075), (.0125, -.0075)]; kw, kh = 260 * sx, 560 * sx
    parts = [base, lid, knuckle('kL', mk, -.0238, -.0107, w, (X, P, kw, kh)), knuckle('kR', mk, .0107, .0238, w, (X, P * 3 + kh, kw, kh)), knuckle('kC', mk, -.0102, .0102, [(.0008, .0075), (.0084, .0075)], (X, P * 5 + 2 * kh, kw, kh))]
    an = lathe([(.0380, 0, 0), (.0380, .0042, .0042), (.0430, .0042, .0042), (.0436, .0036, .0036), (.0500, .0034, .0034), (.0520, .0027, .0027), (.0528, .0014, .0014), (.0529, 0, 0)], center=(.0178, .0026, 0))
    def ad(P_, N, t, a): z = P_[..., 2]; g = sum(groove(z - c, .00022) for c in (.0448, .0458, .0468, .0478)); return -.00035 * g + .00001 * fbm(P_ * 800, 2), dict(dark=np.ones_like(z), ccv=np.clip(g, 0, 1) * .8)
    a = Part('antenna', an, mk, range(8), 12, 260, 200, ad, fit=1.02); a.ext, a.maxd = .001, .0025; a.islands[0]['rect'] = (X + kw + 2 * P, P, 300 * sx, 420 * sx); parts.append(a)
    LIDP = ('lid', 'kC')
    for p in parts:
        p.build_high(); p.build_low(px)
        if not isinstance(p, Body): weight(p.lo) if p.name == 'x' else None
        off = Vector(AX) if p.name in LIDP or p.name in ('kL', 'kR') else Vector(); p.hi.location = off; p.lo.location = off
    bpy.context.view_layer.update(); tr = {p.name: len(p.lo.data.polygons) for p in parts}; print('tris', sum(tr.values()) + 2, tr, 'high', sum(len(p.hi.data.polygons) for p in parts), '%.0fs' % (time.time() - t0), flush=True)
    res = bake('phone', parts, px, spp=(2, 3, 2) if fast else (4, 6, 4)); contact_dirt(res, .5); m = np.zeros((px, px), bool)
    for p in parts:
        for i in p.islands: x, y, w_, h = i['rect']; m[int(y + 1):int(y + h - 1), int(x + 1):int(x + w_ - 1)] = True
    gm = game_material('Phone', finish('phone', res, px, m, q=(94, 92)))
    for p in parts: p.lo.data.materials.clear(); p.lo.data.materials.append(gm); p.lo.hide_render = False
    def join(names, nm, org):
        bpy.ops.object.select_all(action='DESELECT'); obs = [p.lo for p in parts if p.name in names]; lead = obs[0]
        for o in obs: o.select_set(True)
        bpy.context.view_layer.objects.active = lead; bpy.ops.object.transform_apply(location=True); bpy.ops.object.join(); lead.data.transform(Matrix.Translation(-Vector(org))); lead.location = org; lead.name = lead.data.name = nm; return lead
    phone = join(('base', 'kL', 'kR', 'antenna'), 'Phone', (0, 0, 0)); ld = join(LIDP, 'Lid', AX)
    sm = bpy.data.materials.new('PhoneScreen'); sm.use_nodes = True; b = [n for n in sm.node_tree.nodes if n.type == 'BSDF_PRINCIPLED'][0]; b.inputs['Base Color'].default_value = (.015, .02, .025, 1); b.inputs['Roughness'].default_value = .12
    sc = mesh_from('Screen', np.array([(-.018, 0, -.024), (.018, 0, -.024), (.018, 0, .024), (-.018, 0, .024)]), None, np.array([[0, 1, 2, 3]])); uv = sc.data.uv_layers.new(name='UVMap'); uv.data.foreach_set('uv', [0, 0, 1, 0, 1, 1, 0, 1]); sc.data.materials.append(sm)
    bpy.context.view_layer.update(); ld.parent = phone; sc.parent = ld; sc.location = (0, .0006 + WD - .00012, SCZ); bpy.context.view_layer.update()
    if export:
        bpy.ops.object.select_all(action='DESELECT'); [o.select_set(True) for o in (phone, ld, sc)]
        bpy.ops.export_scene.gltf(filepath=OUT, export_format='GLB', use_selection=True, export_apply=False, export_tangents=True, export_image_format='AUTO', export_yup=True, export_animations=False); print('glb %.1f MB' % (os.path.getsize(OUT) / 1e6))
    for p in parts: bpy.data.objects.remove(p.hi, do_unlink=True)
    bpy.ops.outliner.orphans_purge(do_recursive=True); bpy.ops.wm.save_as_mainfile(filepath=f'{HERE}/phone.blend', compress=True); print('bake+export %.0fs' % (time.time() - t0), flush=True)
    check(phone, ld); shots(phone, ld, sc)

def check(phone, ld):
    """lid sweep: any triangle overlap between the halves?"""
    tree = lambda o: BVHTree.FromPolygons([o.matrix_world @ v.co for v in o.data.vertices], [tuple(p.vertices) for p in o.data.polygons]); A = tree(phone); hit = {}
    for a in list(range(0, 181, 5)) + [165, 178]: ld.rotation_euler.x = math.radians(a); bpy.context.view_layer.update(); hit[a] = len(A.overlap(tree(ld)))
    ld.rotation_euler.x = 0; bpy.context.view_layer.update(); print('lid sweep, angles with overlapping triangles:', {k: v for k, v in hit.items() if v} or 'none')

def shots(phone, ld, sc, which=None):
    studio(); R = f'{HERE}/renders'; r = (600, 720)
    G.nt = sc.data.materials[0].node_tree; b = [n for n in G.nt.nodes if n.type == 'BSDF_PRINCIPLED'][0]; u = G.nt.nodes.new('ShaderNodeTexCoord'); s = G.nt.nodes.new('ShaderNodeSeparateXYZ'); G.nt.links.new(u.outputs['UV'], s.inputs[0]); U, V = S(s.outputs[0]), S(s.outputs[1])
    bar = ss(.90, .902, V); arrow = ss(.01, .0, M('ABSOLUTE', U - .5) - (.8 - V) * .5) * ss(.45, .452, V) * ss(.8, .798, V); _in(b.inputs['Emission Color'], cmix(mx(bar, arrow), (.03, .12, .25), (.8, .9, 1.))); b.inputs['Emission Strength'].default_value = .8      # preview only: arrow must point up
    def go(n, ang, cam, tgt, lens=85, res=r, roll=0.):
        if which and n not in which: return
        ld.rotation_euler.x = math.radians(ang); bpy.context.view_layer.update(); shot(f'{R}/phone_{n}.png', cam, tgt, lens, res, 32, roll)
    go('open', 0, (.13, -.44, .14), (0, 0, .044)); go('back', 0, (-.14, .44, .14), (0, 0, .044)); go('keys', 0, (.03, -.16, -.045), (0, 0, .004), 70, (720, 720)); go('closed', 165, (.20, -.27, .16), (0, -.008, .0), 85, (720, 600)); go('closed180', 180, (-.20, -.25, .14), (0, -.008, .0), 85, (720, 600)); go('half', 90, (.27, -.28, .15), (0, -.03, .025), 75, (720, 600)); ld.rotation_euler.x = 0

if __name__ == '__main__':
    main(int(sys.argv[sys.argv.index('--px') + 1]) if '--px' in sys.argv else 2048, '--fast' in sys.argv, '--noexport' not in sys.argv)
