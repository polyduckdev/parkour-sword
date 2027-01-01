"""Small procedural-modelling kit shared by character.py, sword.py and knife.py.

Everything returns a `Part` (vertex list + polygon list). Every primitive is a CLOSED shell with
outward-facing normals (orientation is fixed by the signed volume), so parts are safe with backface culling.
"""
import math
from mathutils import Vector, Matrix

X = Vector((1, 0, 0)); Y = Vector((0, 1, 0)); Z = Vector((0, 0, 1))
PI = math.pi


def V(*a):
    return Vector(a)


def rad(d):
    return d * PI / 180.0


def ss(a, b, x):
    """smoothstep, 0 at a .. 1 at b (a may be > b)."""
    if a == b:
        return 1.0 if x >= a else 0.0
    t = (x - a) / (b - a)
    t = 0.0 if t < 0 else (1.0 if t > 1 else t)
    return t * t * (3 - 2 * t)


def lerp(a, b, t):
    return a + (b - a) * t


def linspace(a, b, n):
    if n == 1:
        return [a]
    return [a + (b - a) * i / (n - 1) for i in range(n)]


def interp(tab, x):
    """Catmull-Rom interpolation of a table [(key, v1, v2, ...), ...] sorted by key. Returns tuple of values."""
    n = len(tab)
    if x <= tab[0][0]:
        return tuple(tab[0][1:])
    if x >= tab[-1][0]:
        return tuple(tab[-1][1:])
    i = 0
    while tab[i + 1][0] < x:
        i += 1
    k0, k1 = tab[i][0], tab[i + 1][0]
    t = (x - k0) / (k1 - k0)
    out = []
    for c in range(1, len(tab[0])):
        p0 = tab[i][c]; p1 = tab[i + 1][c]
        if i > 0:
            m0 = (p1 - tab[i - 1][c]) / (k1 - tab[i - 1][0])
        else:
            m0 = (p1 - p0) / (k1 - k0)
        if i + 2 < n:
            m1 = (tab[i + 2][c] - p0) / (tab[i + 2][0] - k0)
        else:
            m1 = (p1 - p0) / (k1 - k0)
        d = k1 - k0
        t2 = t * t; t3 = t2 * t
        out.append((2 * t3 - 3 * t2 + 1) * p0 + (t3 - 2 * t2 + t) * d * m0 + (-2 * t3 + 3 * t2) * p1 + (t3 - t2) * d * m1)
    return tuple(out)


class Part:
    __slots__ = ("v", "f")

    def __init__(self, v=None, f=None):
        self.v = v if v is not None else []
        self.f = f if f is not None else []

    def add(self, other):
        if other is None:
            return self
        off = len(self.v)
        self.v.extend(other.v)
        self.f.extend(tuple(i + off for i in fc) for fc in other.f)
        return self

    def copy(self):
        return Part([p.copy() for p in self.v], list(self.f))

    def flip(self):
        self.f = [tuple(reversed(fc)) for fc in self.f]
        return self

    def xf(self, M):
        """Apply a 4x4 (or 3x3) matrix."""
        self.v = [M @ p for p in self.v]
        if M.to_3x3().determinant() < 0:
            self.flip()
        return self

    def move(self, d):
        d = Vector(d)
        self.v = [p + d for p in self.v]
        return self

    def mirror_x(self):
        return Part([Vector((-p.x, p.y, p.z)) for p in self.v], [tuple(reversed(fc)) for fc in self.f])

    def volume(self):
        vol = 0.0
        v = self.v
        for fc in self.f:
            a = v[fc[0]]
            for k in range(1, len(fc) - 1):
                vol += a.dot(v[fc[k]].cross(v[fc[k + 1]]))
        return vol / 6.0

    def orient(self):
        if self.volume() < 0:
            self.flip()
        return self

    def tris(self):
        return sum(len(fc) - 2 for fc in self.f)


def join(*parts):
    p = Part()
    for q in parts:
        if q is not None:
            p.add(q)
    return p


def mean(pts):
    c = Vector((0, 0, 0))
    for p in pts:
        c += p
    return c / len(pts)


def sgnpow(x, p):
    return math.copysign(abs(x) ** p, x)


def ell(c, ru, rv, n, au=X, av=Y, power=2.0, rot=0.0):
    """(Super-)ellipse ring of n points around c in the plane spanned by au, av."""
    c = Vector(c)
    e = 2.0 / power
    pts = []
    for k in range(n):
        a = 2 * PI * k / n + rot
        ca, sa = math.cos(a), math.sin(a)
        if power != 2.0:
            ca = sgnpow(ca, e); sa = sgnpow(sa, e)
        pts.append(c + au * (ru * ca) + av * (rv * sa))
    return pts


def loft(rings, cap0=True, cap1=True, wrap=False, orient=True):
    """Skin a list of rings (all same point count). Fan caps at both ends (or wrap rings into a loop)."""
    n = len(rings[0]); m = len(rings)
    v = [Vector(p) for r in rings for p in r]
    f = []
    rows = m if wrap else m - 1
    for i in range(rows):
        i2 = (i + 1) % m
        for j in range(n):
            j2 = (j + 1) % n
            f.append((i * n + j, i * n + j2, i2 * n + j2, i2 * n + j))
    if not wrap:
        if cap0:
            c = len(v); v.append(mean(rings[0]))
            for j in range(n):
                f.append((c, (j + 1) % n, j))
        if cap1:
            c = len(v); v.append(mean(rings[-1])); b = (m - 1) * n
            for j in range(n):
                f.append((c, b + j, b + (j + 1) % n))
    p = Part(v, f)
    if orient:
        p.orient()
    return p


# ---- cross sections for sweep: lists of (u, v); u = along the normal (outward), v = along the binormal
def sec_circle(r, n=8, rv=None):
    rv = r if rv is None else rv
    return [(r * math.cos(2 * PI * k / n), rv * math.sin(2 * PI * k / n)) for k in range(n)]


def sec_rect(w, t, c=None, sink=0.0):
    """Strap section: width w (binormal), thickness t (outward), chamfered outer corners.
    `sink` pushes the base below the surface so the strap never floats."""
    c = min(t * 0.45, w * 0.2) if c is None else c
    h = w / 2
    return [(-sink, -h), (t - c, -h), (t, -h + c), (t, h - c), (t - c, h), (-sink, h)]


def frames(path, normals=None, up=None, closed=False):
    m = len(path)
    out = []
    prevN = None
    for i in range(m):
        if closed:
            T = path[(i + 1) % m] - path[(i - 1) % m]
        else:
            T = path[min(i + 1, m - 1)] - path[max(i - 1, 0)]
        if T.length < 1e-12:
            T = Vector((0, 0, 1))
        T = T.normalized()
        if normals is not None:
            nn = Vector(normals[i])
        elif prevN is not None:
            nn = prevN
        elif up is not None:
            nn = Vector(up)
        else:
            nn = Vector((0, 0, 1)) if abs(T.z) < 0.9 else Vector((1, 0, 0))
        N = nn - T * nn.dot(T)
        if N.length < 1e-9:
            N = T.orthogonal()
        N.normalize()
        prevN = N
        out.append((T, N, T.cross(N)))
    return out


def sweep(path, section, normals=None, up=None, closed=False, scales=None, cap=True):
    """Sweep a 2D section along a path. scales: per path point float or (su, sv)."""
    path = [Vector(p) for p in path]
    fr = frames(path, normals, up, closed)
    rings = []
    for i, p in enumerate(path):
        T, N, B = fr[i]
        su = sv = 1.0
        if scales is not None:
            s = scales[i]
            su, sv = (s if isinstance(s, (tuple, list)) else (s, s))
        rings.append([p + N * (u * su) + B * (v * sv) for (u, v) in section])
    return loft(rings, cap0=cap, cap1=cap, wrap=closed)


def grid_normals(G, center=None, loop_j=False):
    m = len(G); n = len(G[0])
    N = [[None] * n for _ in range(m)]
    for i in range(m):
        i0 = max(i - 1, 0); i1 = min(i + 1, m - 1)
        for j in range(n):
            if loop_j:
                j0 = (j - 1) % n; j1 = (j + 1) % n
            else:
                j0 = max(j - 1, 0); j1 = min(j + 1, n - 1)
            nn = (G[i1][j] - G[i0][j]).cross(G[i][j1] - G[i][j0])
            if nn.length < 1e-14:
                nn = Vector((0, 0, 1))
            nn.normalize()
            if center is not None:
                c = center(G[i][j]) if callable(center) else center
                if nn.dot(G[i][j] - c) < 0:
                    nn.negate()
            N[i][j] = nn
    return N


def grid_shell(G, thick=0.006, center=None, loop_j=False, inner=None):
    """Closed shell from a point grid G[i][j] (outer surface) and an inner surface (given, or offset by `thick`
    against the outward normal; `center` = Vector or callable p->Vector used to decide which way is outward)."""
    m = len(G); n = len(G[0])
    if inner is None:
        N = grid_normals(G, center, loop_j)
        inner = [[G[i][j] - N[i][j] * thick for j in range(n)] for i in range(m)]
    v = [Vector(p) for row in G for p in row] + [Vector(p) for row in inner for p in row]
    o = lambda i, j: i * n + (j % n)
    q = lambda i, j: m * n + i * n + (j % n)
    f = []
    cols = n if loop_j else n - 1
    for i in range(m - 1):
        for j in range(cols):
            f.append((o(i, j), o(i, j + 1), o(i + 1, j + 1), o(i + 1, j)))
            f.append((q(i, j), q(i + 1, j), q(i + 1, j + 1), q(i, j + 1)))
    for j in range(cols):
        f.append((o(0, j + 1), o(0, j), q(0, j), q(0, j + 1)))
        f.append((o(m - 1, j), o(m - 1, j + 1), q(m - 1, j + 1), q(m - 1, j)))
    if not loop_j:
        for i in range(m - 1):
            f.append((o(i, 0), o(i + 1, 0), q(i + 1, 0), q(i, 0)))
            f.append((o(i + 1, n - 1), o(i, n - 1), q(i, n - 1), q(i + 1, n - 1)))
    return Part(v, f).orient()


def surf_normal(surf, s, t, center=None, eps=1e-3):
    p = surf(s, t)
    n = (surf(s + eps, t) - surf(s - eps, t)).cross(surf(s, t + eps) - surf(s, t - eps))
    if n.length < 1e-14:
        n = Vector((0, 0, 1))
    n.normalize()
    if center is not None:
        c = center(p) if callable(center) else center
        if n.dot(p - c) < 0:
            n.negate()
    return p, n


def plate(surf, ns, nt, thick, center, trim=0.0, trim_n=6, srange=(-1, 1), trange=(0, 1), trim_out=0.4):
    """Plate (thick shell) from a parametric surface surf(s, t) -> Vector. Returns (shell, trim_or_None).
    trim = radius of a rolled edge swept around the plate perimeter."""
    ss_ = linspace(srange[0], srange[1], ns); ts = linspace(trange[0], trange[1], nt)
    G = [[surf(s, t) for s in ss_] for t in ts]
    shell = grid_shell(G, thick, center)
    tr = None
    if trim > 0:
        N = grid_normals(G, center)
        idx = [(0, j) for j in range(ns)] + [(i, ns - 1) for i in range(1, nt)] + \
              [(nt - 1, j) for j in range(ns - 2, -1, -1)] + [(i, 0) for i in range(nt - 2, 0, -1)]
        path = [G[i][j] + N[i][j] * (trim * trim_out - thick * 0.5) for (i, j) in idx]
        nor = [N[i][j] for (i, j) in idx]
        tr = sweep(path, sec_circle(trim, trim_n), normals=nor, closed=True)
    return shell, tr


def ellipsoid(c, r, n=10, m=6, M=None):
    """Ellipsoid, radii r=(rx, ry, rz), optional 3x3 rotation M."""
    c = Vector(c)
    rings = []
    for i in range(1, m):
        th = PI * i / m
        z = -math.cos(th); s = math.sin(th)
        rings.append([Vector((r[0] * s * math.cos(2 * PI * k / n), r[1] * s * math.sin(2 * PI * k / n), r[2] * z)) for k in range(n)])
    p = loft(rings, orient=False)
    p.v[-2] = Vector((0, 0, -r[2])); p.v[-1] = Vector((0, 0, r[2]))
    if M is not None:
        p.v = [M @ q for q in p.v]
    p.v = [q + c for q in p.v]
    return p.orient()


def basis(normal, up=Z):
    """3x3 matrix with columns (right, up', normal)."""
    n = Vector(normal).normalized()
    u = Vector(up) - n * Vector(up).dot(n)
    if u.length < 1e-6:
        u = n.orthogonal()
    u.normalize()
    r = u.cross(n)
    return Matrix((r, u, n)).transposed()


def rivet(p, normal, r=0.004, h=None, n=6):
    """Small dome sitting on (and sunk into) a surface point p."""
    h = r * 0.75 if h is None else h
    M = basis(normal)
    p = Vector(p)
    rings = [[p + M @ Vector((rr * math.cos(2 * PI * k / n), rr * math.sin(2 * PI * k / n), zz)) for k in range(n)]
             for rr, zz in ((r, -h * 0.8), (r, h * 0.15), (r * 0.62, h * 0.8))]
    prt = loft(rings, orient=False)
    prt.v[-1] = p + M @ Vector((0, 0, h))
    return prt.orient()


def rrect(w, h, r, k=3):
    """Rounded rectangle outline (list of (x, y)), corner radius r, k points per corner."""
    r = min(r, w / 2 - 1e-5, h / 2 - 1e-5)
    pts = []
    for cx, cy, a0 in ((w / 2 - r, h / 2 - r, 0), (-w / 2 + r, h / 2 - r, 90), (-w / 2 + r, -h / 2 + r, 180), (w / 2 - r, -h / 2 + r, 270)):
        for i in range(k):
            a = rad(a0 + 90.0 * i / (k - 1))
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


def rbox(c, size, M=None, r=0.006, bev=0.003, k=3):
    """Rounded box. size=(sx, sy, sz) full extents in the local frame given by 3x3 matrix M (columns = axes)."""
    c = Vector(c)
    sx, sy, sz = size
    M = M if M is not None else Matrix.Identity(3)
    bev = min(bev, sz * 0.45)
    rings = []
    for zz, ins in ((-sz / 2, bev), (-sz / 2 + bev, 0), (sz / 2 - bev, 0), (sz / 2, bev)):
        o = rrect(sx - 2 * ins, sy - 2 * ins, max(r - ins, 1e-4), k)
        rings.append([c + M @ Vector((x, y, zz)) for (x, y) in o])
    return loft(rings)


def buckle(c, M, w=0.04, h=0.045, bar=0.0035, prong=True, k=3):
    """Rectangular buckle frame lying in the local XY plane of M (local Z = surface normal), plus prong."""
    c = Vector(c)
    o = rrect(w, h, min(w, h) * 0.28, k)
    path = [c + M @ Vector((x, y, bar * 0.6)) for (x, y) in o]
    nz = M @ Vector((0, 0, 1))
    p = sweep(path, sec_circle(bar, 6), normals=[nz] * len(path), closed=True)
    if prong:
        p.add(rbox(c + M @ Vector((0, 0, bar * 1.1)), (w * 0.98, bar * 1.5, bar * 1.4), M, r=bar * 0.5, bev=bar * 0.3, k=2))
    return p


def tube(rings_spec, n=12, au=X, av=Y, power=2.0, rot=0.0, cap0=True, cap1=True):
    """Loft from [(center, ru, rv), ...]."""
    return loft([ell(c, ru, rv, n, au, av, power, rot) for (c, ru, rv) in rings_spec], cap0, cap1)
