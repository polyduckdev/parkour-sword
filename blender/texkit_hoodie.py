"""Texture painting in numpy for the hoodie character: every texel knows its 3D position, so detail has a real size in
millimetres and no seams.  Height fields are in millimetres and become tangent space normal maps (OpenGL, +Y up)."""
import os, math
import numpy as np
from scipy import ndimage
from scipy.spatial import cKDTree

_rng = np.random.default_rng(7)
_VOL = ndimage.gaussian_filter(_rng.standard_normal((96, 96, 96)).astype(np.float32), 0.9, mode="wrap")
_VOL = (_VOL / _VOL.std()).astype(np.float32)


def ss(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def noise(P, scale_mm, seed=0):
    """Smooth 3D noise (mean 0, std about 1). P in metres, feature size in mm."""
    f = 1000.0 / (scale_mm * 0.45)
    o = np.array([13.1, 47.7, 81.3]) * (seed + 1)
    return ndimage.map_coordinates(_VOL, (P * f + o).T, order=1, mode="grid-wrap").astype(np.float32)


def fbm(P, scale_mm, oct=4, gain=.5, seed=0):
    s = 0; a = 1; n = 0
    for i in range(oct):
        s = s + a * noise(P, scale_mm / 2 ** i, seed + i * 5); n += a * a; a *= gain
    return s / math.sqrt(n)


class Raster:
    """UV layout -> for every texel: triangle + barycentrics."""
    def __init__(self, uv, tri, size, tri_uv=None):
        """uv (ntri, 3, 2) with v up; tri (ntri, 3) vertex indices."""
        self.size = size; self.tri = tri; self.uv = uv
        tid = np.full((size, size), -1, np.int32)
        b0 = np.zeros((size, size), np.float32); b1 = np.zeros((size, size), np.float32)
        p = np.stack([uv[..., 0] * size - .5, (1 - uv[..., 1]) * size - .5], -1)
        lo = np.clip(np.floor(p.min(1)).astype(int), 0, size - 1); hi = np.clip(np.ceil(p.max(1)).astype(int), 0, size - 1)
        det = (p[:, 1, 1] - p[:, 2, 1]) * (p[:, 0, 0] - p[:, 2, 0]) + (p[:, 2, 0] - p[:, 1, 0]) * (p[:, 0, 1] - p[:, 2, 1])
        for t in np.where(np.abs(det) > 1e-9)[0]:
            x0, y0 = lo[t]; x1, y1 = hi[t]
            X = np.arange(x0, x1 + 1, dtype=np.float32)[None]; Y = np.arange(y0, y1 + 1, dtype=np.float32)[:, None]
            a, b, c = p[t]
            l0 = ((b[1] - c[1]) * (X - c[0]) + (c[0] - b[0]) * (Y - c[1])) / det[t]
            l1 = ((c[1] - a[1]) * (X - c[0]) + (a[0] - c[0]) * (Y - c[1])) / det[t]
            e = 1e-4; m = (l0 >= -e) & (l1 >= -e) & (l0 + l1 <= 1 + e)
            if m.any():
                s = (slice(y0, y1 + 1), slice(x0, x1 + 1))
                tid[s][m] = t; b0[s][m] = l0[m]; b1[s][m] = l1[m]
        self.mask = tid >= 0
        self.tid = tid[self.mask]; self.b = np.stack([b0[self.mask], b1[self.mask]], 1)
        # nearest covered texel for the padding around the islands
        self.near = None

    def part(self, a, b):
        """Same layout, only the covered texels a..b (painting in slices keeps the memory small)."""
        import copy
        r = copy.copy(self); r.tid = self.tid[a:b]; r.b = self.b[a:b]; return r

    def interp(self, A):
        """Vertex attribute -> covered texels."""
        A = np.asarray(A, np.float32); T = self.tri[self.tid]
        b0, b1 = self.b[:, 0], self.b[:, 1]; b2 = 1 - b0 - b1
        if A.ndim == 2: b0, b1, b2 = b0[:, None], b1[:, None], b2[:, None]
        return A[T[:, 0]] * b0 + A[T[:, 1]] * b1 + A[T[:, 2]] * b2

    def corner(self, A):
        """Per-corner attribute (ntri, 3[, k]) -> covered texels."""
        A = np.asarray(A, np.float32)[self.tid]
        b0, b1 = self.b[:, 0], self.b[:, 1]; b2 = 1 - b0 - b1
        if A.ndim == 3: b0, b1, b2 = b0[:, None], b1[:, None], b2[:, None]
        return A[:, 0] * b0 + A[:, 1] * b1 + A[:, 2] * b2

    def image(self, x, pad=24):
        if self.near is None:
            d, i = ndimage.distance_transform_edt(~self.mask, return_indices=True)
            self.near = i.astype(np.int32)
        x = np.asarray(x, np.float32)
        im = np.zeros((self.size, self.size) + x.shape[1:], np.float32); im[self.mask] = x
        return im[self.near[0], self.near[1]]

    def metric(self, V):
        """mm per texel along u and v for every covered texel."""
        P = V[self.tri]; U = self.uv * self.size
        e1, e2 = P[:, 1] - P[:, 0], P[:, 2] - P[:, 0]; d1, d2 = U[:, 1] - U[:, 0], U[:, 2] - U[:, 0]
        det = d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0]; det = np.where(np.abs(det) < 1e-9, 1e-9, det)[:, None]
        du = (e1 * d2[:, 1:] - e2 * d1[:, 1:]) / det; dv = (e2 * d1[:, :1] - e1 * d2[:, :1]) / det
        m = np.stack([np.linalg.norm(du, axis=1), np.linalg.norm(dv, axis=1)], 1) * 1000
        m = np.clip(m, 1e-3, 20)
        # smooth between triangles
        vm = np.zeros((len(V), 2)); cn = np.zeros(len(V))
        for k in range(3):
            np.add.at(vm, self.tri[:, k], m); np.add.at(cn, self.tri[:, k], 1)
        return self.interp(vm / np.maximum(cn, 1)[:, None])

    def normal(self, h, V, strength=1.0):
        """Height (mm, covered texels) -> normal map image 0..1."""
        H = self.image(h)
        m = self.image(self.metric(V)); g = strength
        dx = (np.roll(H, -1, 1) - np.roll(H, 1, 1)) * .5 / m[..., 0] * g
        dy = (np.roll(H, -1, 0) - np.roll(H, 1, 0)) * .5 / m[..., 1] * g      # image y runs down = -v
        n = np.stack([-dx, dy, np.ones_like(dx)], -1)
        n /= np.linalg.norm(n, axis=-1, keepdims=True)
        return n * .5 + .5


def scatter(V, tri, density_mm2, seed=1, weight=None):
    """Random points on the surface (points per mm2)."""
    r = np.random.default_rng(seed); P = V[tri]
    A = np.linalg.norm(np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0]), axis=1) / 2 * 1e6
    if weight is not None: A = A * weight[tri].mean(1)
    n = r.poisson(A * density_mm2); t = np.repeat(np.arange(len(tri)), n)
    a, b = r.random(len(t)), r.random(len(t)); m = a + b > 1; a[m], b[m] = 1 - a[m], 1 - b[m]
    q = P[t]
    return q[:, 0] + (q[:, 1] - q[:, 0]) * a[:, None] + (q[:, 2] - q[:, 0]) * b[:, None], t


def cells(P, pts, k=2):
    """Distances (mm) to the nearest scattered points."""
    d, i = cKDTree(pts).query(P, k=k, workers=2)
    return (d * 1000).astype(np.float32), i


def srgb(x):
    x = np.clip(x, 0, 1)
    return np.where(x <= .0031308, x * 12.92, 1.055 * np.power(x, 1 / 2.4) - .055)


def mix(a, b, t):
    t = np.asarray(t, np.float32)
    if np.ndim(a) > 1 or np.ndim(b) > 1 or (np.ndim(a) == 1 and len(np.atleast_1d(a)) in (3,)):
        t = t[..., None]
    return np.asarray(a, np.float32) * (1 - t) + np.asarray(b, np.float32) * t


def save(path, im, q=94):
    from PIL import Image
    a = (np.clip(im, 0, 1) * 255 + .5).astype(np.uint8)
    im = Image.fromarray(a)
    im.save(path, **({"quality": q, "subsampling": 0} if path.endswith(".jpg") else {"compress_level": 6}))


def in_slices(R, fn, step=1500000):
    """fn(R of a slice) -> tuple of per texel arrays; joined as float32."""
    n = len(R.tid); out = None
    for a in range(0, n, step):
        q = fn(R.part(a, min(a + step, n)))
        if out is None: out = [np.empty((n,) + x.shape[1:], np.float32) for x in q]
        for o, x in zip(out, q): o[a:a + step] = x
    return out


def save_set(outdir, name, R, V, color, rough, ao, height, metal=None, alpha=None, strength=1.0, normal=None):
    """color = sRGB 0..1 per covered texel."""
    os.makedirs(outdir, exist_ok=True); p = lambda k, e="jpg": os.path.join(outdir, f"{name}_{k}.{e}")
    save(p("color"), R.image(color), 94)
    save(p("orm"), R.image(np.stack([ao, rough, metal if metal is not None else np.zeros_like(rough)], 1)), 92)
    n = normal if normal is not None else R.normal(height, V, strength)
    save(p("normal"), n, 96)
