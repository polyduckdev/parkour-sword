"""Helpers for the rooftop props: RB = MeshBuilder with texture-space UVs, baked vertex dirt/AO, weighted normals and a glb
writer whose materials point to the shared texture files in assets/textures/roof (nothing is embedded)."""
import bpy, bmesh, math, os, sys, json, struct, random
import numpy as np
sys.path.insert(0, "/home/claude/game/blender")
from env_common import (T, R, S, xform, frame, newell, aim, cbox_geo, prism_geo, cyl_geo, lathe_geo, tube_geo, ring_geo, MB,
                        col_box, col_hull, check_closed, new_collection, COL_SUFFIX)
from mathutils import Vector
from mathutils.bvhtree import BVHTree
BASE = "/home/claude/game"; ROOF = BASE + "/assets/models/roof"; TEXR = BASE + "/assets/textures/roof"; TMP = BASE + "/blender/out_roof"
os.makedirs(ROOF, exist_ok=True); os.makedirs(TMP, exist_ok=True)

def lin(r, g, b):
    f = lambda c: c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4
    return [f(r / 255), f(g / 255), f(b / 255)]
# name: (texture set, tint sRGB, roughness factor, metallic factor, options)
W = (255, 255, 255)
MATS = {
    "galv": ("rt_galv", W, 1, 1, {}), "galv_dark": ("rt_galv", (150, 152, 156), 1, 1, {}),
    "paint_white": ("rt_paint", (244, 243, 238), 1, 1, {}), "paint_beige": ("rt_paint", (222, 212, 190), 1, 1, {}), "paint_grey": ("rt_paint", (158, 164, 168), 1, 1, {}),
    "paint_dark": ("rt_paint", (84, 90, 96), 1, 1, {}), "paint_green": ("rt_paint", (92, 124, 104), 1, 1, {}), "paint_red": ("rt_paint", (196, 62, 48), 1, 1, {}),
    "paint_yellow": ("rt_paint", (232, 176, 44), 1, 1, {}), "paint_blue": ("rt_paint", (70, 104, 142), 1, 1, {}), "black": ("rt_paint", (68, 70, 72), 1, 1, {}),
    "rusty": ("rt_rusty", W, 1, 1, {}), "burnt": ("rt_rusty", (214, 150, 122), 1, 1, {}), "rusty_red": ("rt_rusty", (236, 168, 148), 1, 1, {}),
    "wood": ("rt_wood", W, 1, 1, {}), "wood_warm": ("rt_wood", (240, 212, 180), 1, 1, {}), "wood_dark": ("rt_wood", (150, 120, 96), 1, 1, {}), "wood_new": ("rt_wood", (255, 232, 190), 1, 1, {}),
    "brick": ("rt_brick", W, 1, 1, {}), "concrete": ("rt_concrete", W, 1, 1, {}), "concrete_light": ("rt_concrete", (255, 252, 244), 1, 1, {}), "sack": ("rt_sack", W, 1, 1, {}), "paper": ("rt_plastic", (214, 200, 172), 1, 1, {}),
    "solar": ("rt_solar", W, 1, 1, {}), "soil": ("rt_soil", W, 1, 1, {}), "terracotta": ("rt_concrete", (214, 128, 88), 1, 1, {}),
    "rubber": ("rt_plastic", (72, 73, 75), 1, 1, {}), "plastic_grey": ("rt_plastic", (176, 180, 184), .9, 1, {}), "plastic_white": ("rt_plastic", (250, 250, 246), .85, 1, {}), "plastic_orange": ("rt_plastic", (240, 112, 40), .85, 1, {}),
    "insul": ("rt_insul", W, 1, 1, {}), "detail": ("rt_detail", W, 1, 1, {}), "detail_cut": ("rt_detail", W, 1, 1, dict(cut=.45, two=True)),
    "tarp": ("rt_tarp", W, 1, 1, dict(two=True)), "plants": ("rt_plants", W, 1, 1, dict(cut=.42, two=True)), "art": ("rt_art", W, 1, 1, {}),
    "dark": (None, (14, 15, 16), .9, 0, {}), "glass": (None, (150, 190, 186), .04, 0, dict(alpha=.20)), "glass_edge": (None, (44, 104, 84), .08, 0, {}), "dome": (None, (216, 226, 230), .12, 0, dict(alpha=.50)),
    "window": (None, (24, 30, 34), .05, 0, {}), "steel": (None, (186, 188, 190), .28, 1, {}), "stainless": (None, (160, 162, 164), .36, 1, {}),
    "glow_red": (None, (190, 24, 18), .3, 0, dict(emit=(255, 30, 16), es=1.1)), "glow_green": (None, (30, 150, 84), .3, 0, dict(emit=(40, 255, 130), es=.7)), "glow_warm": (None, (250, 226, 180), .2, 0, dict(emit=(255, 196, 110), es=.55)),
    "fabric_sofa": ("rt_fabric", (150, 92, 66), 1, 1, {}), "fabric_dark": ("rt_fabric", (104, 66, 50), 1, 1, {}), "fabric_pillow": ("rt_fabric", (72, 104, 112), 1, 1, {}), "fabric_lace": ("rt_fabric", (248, 246, 238), 1, 1, {}),
    "facade": ("rt_facade", W, 1, 1, dict(emit=W, es=.16, emtex="rt_facade_emit.jpg")), "street": ("rt_street", W, 1, 1, {}), "beacon": (None, (150, 20, 14), .4, 0, dict(emit=(255, 40, 20), es=1.5)),
    "hang": ("rt_hang", W, 1, 1, {}), "hang_cut": ("rt_hang", W, 1, 1, dict(cut=.40, two=True)), "masonite": ("rt_plastic", (160, 118, 82), .95, 1, {}), "rust_blue": ("rt_rusty", (176, 206, 240), 1, 1, {}),
    "plastic_red": ("rt_plastic", (206, 52, 40), .85, 1, {}), "plastic_green": ("rt_plastic", (48, 112, 74), .85, 1, {}), "sole": ("rt_plastic", (252, 248, 236), .9, 1, {}), "bottle": (None, (66, 34, 14), .07, 0, {}), "char": ("rt_plastic", (74, 69, 65), 1.3, 1, {}),
    "wind_orange": ("rt_sack", (255, 120, 40), .9, 0, dict(two=True)), "wind_white": ("rt_sack", (255, 255, 250), .9, 0, dict(two=True)),
}
SETM = {"rt_wood": (2., 1.), "rt_sack": (1., 1.), "rt_soil": (1., 1.), "rt_plastic": (1., 1.), "rt_solar": (1.05, 1.75), "rt_fabric": (.5, .5)}
ALONG = {"insul", "rubber"}                    # u always runs along the member
def setof(m): return MATS[m][0]
def uvm(m): return SETM.get(setof(m), (2., 2.))

class RB(MB):
    """front = -Y in Blender = +Z in Godot"""
    def __init__(self, name, seed=None):
        super().__init__(name, seed if seed is not None else sum(map(ord, name))); self.cols = []; self.noao = set(); self.FB = []; self.thin = .0135
    def add(self, V, F, mat, M=None, kinds=None, smooth=True, name="part", uvs=None, uvfn=None, ao=True, grain=None, **kw):
        Vl = np.asarray(V, float).reshape(-1, 3); Vw = xform(M, Vl)
        o = np.array([self.rng.random(), self.rng.random()]); board = self.rng.randrange(8)
        if uvs is None and uvfn is None:
            ext = Vl.max(0) - Vl.min(0); g = int(np.argmax(ext)) if grain is None else grain; gd = (M[:3, g] if M is not None else np.eye(3)[g]).copy(); gd /= np.linalg.norm(gd); uvs = []
            for fi, f in enumerate(F):
                mn = mat.get(kinds[fi], mat.get('default')) if isinstance(mat, dict) else mat; mu, mv = uvm(mn); P = Vw[list(f)]; n = newell(P); ln = np.linalg.norm(n); n = n / (ln + 1e-15)
                if setof(mn) == "rt_wood":
                    if abs(n @ gd) > .8: a = np.eye(3)[np.argmin(np.abs(n))]; u = np.cross(n, a); u /= np.linalg.norm(u); w = np.cross(n, u); uvs.append([((p @ u) * .06 + o[0], (p @ w) * 1. + o[1]) for p in P]); continue
                    w = np.cross(n, gd); w /= np.linalg.norm(w) + 1e-12; w *= 1 if w[np.argmax(np.abs(w))] > 0 else -1; q = Vw @ w; uvs.append([((p @ gd) / 2 + o[0], (p @ w - q.min()) + board / 8 + .004) for p in P]); continue
                if abs(n[2]) > .75: uvs.append([(p[0] / mu + o[0], p[1] / mv + o[1]) for p in P]); continue
                u = np.cross((0, 0, 1.), n); u /= np.linalg.norm(u); w = np.cross(n, u)
                if mn in ALONG and abs(gd[2]) > .7: uvs.append([((p @ w) / mu + o[0], (p @ u) / mv + o[1]) for p in P])
                else: uvs.append([((p @ u) / mu + o[0], (p @ w) / mv + o[1]) for p in P])
        elif uvfn is not None and uvs is None:
            uvs = [[tuple(uvfn(Vl[i], Vw[i], kinds[fi] if kinds else None)) for i in f] for fi, f in enumerate(F)]
        pid = super().add(V, F, mat, M, kinds, True, name, uvs=uvs)
        self.FB += [1 if kinds and kinds[fi] == 'bev' else 0 for fi in range(len(F))]
        if not ao: self.noao.add(pid)
        return pid
    def _round(self, V, F, K, mat, M, name, rings, n, closed_around=True, **kw):
        """uv for surfaces of revolution: rings = list of vertex-index rings"""
        Vl = np.asarray(V, float); mn0 = mat if isinstance(mat, str) else mat.get('side', mat.get('default')); mu, mv = uvm(mn0); ro = {}; 
        cen = [Vl[r].mean(0) for r in rings]; rad = [np.linalg.norm(Vl[r] - c, axis=1).mean() for r, c in zip(rings, cen)]; Rm = max(rad); s = [0.]
        for a in range(1, len(rings)): s.append(s[-1] + float(np.hypot(np.linalg.norm(cen[a] - cen[a - 1]), rad[a] - rad[a - 1])))
        for a, r in enumerate(rings):
            for k, i in enumerate(r): ro[i] = (a, k, len(r))
        ax = (M[:3, 2] if M is not None else np.array((0, 0, 1.))); up = abs(ax[2]) / np.linalg.norm(ax) > .7; circ = max(1, round(2 * np.pi * Rm / mu * 4)) / 4 if 2 * np.pi * Rm > mu * .6 else 2 * np.pi * Rm / mu
        wood = setof(mn0) == "rt_wood"; o = (self.rng.random(), self.rng.random()); uvs = []
        for fi, f in enumerate(F):
            if K and K[fi] != 'side':
                uvs.append([(Vl[i][0] / mu + o[0], Vl[i][1] / mv + o[1]) for i in f]); continue
            ks = [ro[i][1] for i in f if ro[i][2] > 1]; wrap = max(ks) - min(ks) > n / 2; pu = []
            for i in f:
                a, k, c = ro[i]; k = (k + n if wrap and k < n / 2 else k) if c > 1 else float(np.mean([kk + n if wrap and kk < n / 2 else kk for kk in ks])); th = k / n
                if wood: pu.append((s[a] / 2 + o[0], th * max(1, round(2 * np.pi * Rm * 8)) / 8))
                elif up and mn0 not in ALONG: pu.append((th * circ + o[0], s[a] / mv * (1 if ax[2] > 0 else -1) + o[1]))
                else: pu.append((s[a] / mu + o[0], th * circ * mu / mv + o[1]))
            uvs.append(pu)
        return self.add(V, F, mat, M, K, name=name, uvs=uvs, **kw)
    def cyl(self, r0, r1, h, mat, n=12, M=None, name="cyl", **kw):
        V, F, K = cyl_geo(r0, r1, h, n); return self._round(V, F, K, mat, M, name, [list(range(n)), list(range(n, 2 * n))], n, **kw)
    def lathe(self, prof, mat, n=16, M=None, name="lathe", **kw):
        V, F, K = lathe_geo(prof, n); rings = []; c = 0
        for r, z in prof: m = 1 if r <= 1e-9 else n; rings.append(list(range(c, c + m))); c += m
        return self._round(V, F, K, mat, M, name, rings, n, **kw)
    def tube(self, P, r, mat, ns=8, closed=False, M=None, name="tube", **kw):
        V, F, K = tube_geo(P, r, ns, closed); n = len(P); mn = mat; mu, mv = uvm(mn); P = np.array(P, float); cl = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(np.concatenate([P, P[:1]]) if closed else P, axis=0), axis=1))]); rr = r if np.isscalar(r) else float(np.mean(r)); o = (self.rng.random(), self.rng.random()); uvs = []
        for fi, f in enumerate(F):
            if K[fi] != 'side': uvs.append([(V[i][0] / mu, V[i][2] / mv + V[i][1]) for i in f]); continue
            i0, k0 = fi // ns, fi % ns; uvs.append([(cl[i0] / mu + o[0], k0 * 2 * np.pi * rr / ns / mv + o[1]), (cl[i0] / mu + o[0], (k0 + 1) * 2 * np.pi * rr / ns / mv + o[1]), (cl[i0 + 1] / mu + o[0], (k0 + 1) * 2 * np.pi * rr / ns / mv + o[1]), (cl[i0 + 1] / mu + o[0], k0 * 2 * np.pi * rr / ns / mv + o[1])])
        return self.add(V, F, mat, M, K, name=name, uvs=uvs, **kw)
    def ring(self, prof, mat, n=24, M=None, name="ring", **kw):
        V, F = ring_geo(prof, n); mu, mv = uvm(mat); m = len(prof); Rm = max(p[0] for p in prof); circ = max(.25, round(2 * np.pi * Rm / mu * 4) / 4); pp = [prof[i] for i in range(m)]; L = [0.]
        for i in range(m): a, b = pp[i], pp[(i + 1) % m]; L.append(L[-1] + math.hypot(a[0] - b[0], a[1] - b[1]))
        uvs = [[(k / n * circ, L[j] / mv), ((k + 1) / n * circ, L[j] / mv), ((k + 1) / n * circ, L[j + 1] / mv), (k / n * circ, L[j + 1] / mv)] for k in range(n) for j in range(m)]
        return self.add(V, F, mat, M, None, name=name, uvs=uvs, **kw)
    def box(self, lo, hi, mat, b=.006, M=None, name="box", **kw):
        if min(abs(hi[i] - lo[i]) for i in range(3)) < self.thin: b = 0
        return super().box(lo, hi, mat, bevel=b, M=M, name=name, **kw)
    def c(self, x, y, z, sx, sy, sz, mat, b=.006, rot=None, **kw):
        """box: centre x,y, bottom z"""
        M = None if rot is None else T(x, y, z + sz / 2) @ rot
        return self.box((-sx / 2, -sy / 2, -sz / 2), (sx / 2, sy / 2, sz / 2), mat, b, M=M, **kw) if M is not None else self.box((x - sx / 2, y - sy / 2, z), (x + sx / 2, y + sy / 2, z + sz), mat, b, **kw)
    def bar(self, p0, p1, w, d, mat, b=.004, up=(0, 0, 1), **kw):
        """rectangular member from p0 to p1; w = width across, d = depth along 'up'"""
        p0 = np.array(p0, float); p1 = np.array(p1, float); z = p1 - p0; L = np.linalg.norm(z); z /= L; u = np.array(up, float); 
        if abs(u @ z) > .95: u = np.array((0, 1., 0))
        x = np.cross(u, z); x /= np.linalg.norm(x); y = np.cross(z, x); V, F, K = cbox_geo(w / 2, d / 2, L / 2, b); return self.add(V, F, mat, frame((p0 + p1) / 2, x, y, z), K, **kw)
    def quad(self, P, rect, mat="detail_cut", name="sheet", **kw):
        """4 corners (bl, br, tr, tl); rect = (x0,y0,x1,y1) in atlas metres (y down)"""
        x0, y0, x1, y1 = rect; A = 2.0; uv = [(x0 / A, 1 - y1 / A), (x1 / A, 1 - y1 / A), (x1 / A, 1 - y0 / A), (x0 / A, 1 - y0 / A)]
        return self.add(P, [(0, 1, 2, 3)], mat, None, ['sheet'], name=name, uvs=[uv], **kw)
    def bolt(self, p, d, r=.011, h=.008, mat="galv_dark"): M, _ = aim(p, np.array(p, float) + np.array(d, float)); self.cyl(r, r * .9, h, mat, 6, M, "bolt", ao=False)
    def col(self, lo, hi, M=None): self.cols.append(('b', lo, hi, M))
    def hull(self, pts): self.cols.append(('h', pts))

DIRT = np.array([.60, .55, .47]); DUST = np.array([.95, .925, .88])
def bake_vertex(ob, mb, ground=True, rays=20, reach=.55, grime=.22):
    me = ob.data; co = [v.co.copy() for v in me.vertices]; polys = [tuple(p.vertices) for p in me.polygons]; nv = len(co)
    alpha = {i for i, m in enumerate(me.materials) if MATS[m.name][4].get("cut") or MATS[m.name][4].get("alpha")}
    solid = [p for p, q in zip(polys, me.polygons) if q.material_index not in alpha]
    if ground: co2 = co + [Vector((-50, -50, -.001)), Vector((50, -50, -.001)), Vector((50, 50, -.001)), Vector((-50, 50, -.001))]; solid.append((nv, nv + 1, nv + 2, nv + 3))
    else: co2 = co
    bvh = BVHTree.FromPolygons(co2, solid); rng = np.random.default_rng(1); a = rng.random((rays, 2)); rr = np.sqrt(a[:, 0]); D = np.stack([rr * np.cos(2 * np.pi * a[:, 1]), rr * np.sin(2 * np.pi * a[:, 1]), np.sqrt(1 - a[:, 0])], 1)
    col = me.color_attributes.new("Col", 'FLOAT_COLOR', 'CORNER'); bev = me.attributes.get("bev"); cache = {}
    for p in me.polygons:
        n = p.normal; c = p.center; isb = bev.data[p.index].value if bev else 0
        t = n.orthogonal().normalized(); b = n.cross(t)
        for li in p.loop_indices:
            vi = me.loops[li].vertex_index; v = co[vi]
            if p.material_index in alpha: col.data[li].color = (1, 1, 1, 1); continue
            key = (vi, round(n.x, 1), round(n.y, 1), round(n.z, 1)); k = cache.get(key)
            if k is None:
                o = v.lerp(c, .06) + n * .004; hit = 0.
                for d in D:
                    h = bvh.ray_cast(o, t * float(d[0]) + b * float(d[1]) + n * float(d[2]), reach)
                    if h[0] is not None: hit += 1 - .5 * h[3] / reach
                ao = 1 - hit / rays; g = max(0., 1 - v.z / grime) if ground and n.z < .6 else 0.; f = np.ones(3) * (.42 + .58 * ao)
                f = f * (1 - g * .8) + f * DIRT * g * .8
                if n.z > .7: f = f * DUST
                k = f * (1.0 if isb else .88); cache[key] = k
            col.data[li].color = (float(k[0]), float(k[1]), float(k[2]), 1)
    me.color_attributes.active_color = col; me.color_attributes.render_color_index = 0

def to_obj(mb, name=None, cut=(.22,), sharp=46, ground=True, ao=True, reach=.55):
    for m in set(mb.FM):
        if bpy.data.materials.get(m) is None:
            k = bpy.data.materials.new(m); k.use_nodes = True
    ob = mb.to_object(name or mb.name); me = ob.data
    if len(mb.FB) == len(me.polygons): a = me.attributes.new("bev", 'INT', 'FACE'); a.data.foreach_set("value", mb.FB)
    if ground and ao:
        for z in cut:
            if max(v.co.z for v in me.vertices) < z * 2.5: continue
            bm = bmesh.new(); bm.from_mesh(me); fs = [f for f in bm.faces if f.calc_area() > .03 and abs(f.normal.z) < .5]; ed = {e for f in fs for e in f.edges}; vs = {v for f in fs for v in f.verts}
            bmesh.ops.bisect_plane(bm, geom=fs + list(ed) + list(vs), plane_co=(0, 0, z), plane_no=(0, 0, 1)); bm.to_mesh(me); bm.free()
    me.polygons.foreach_set("use_smooth", [True] * len(me.polygons)); me.set_sharp_from_angle(angle=math.radians(sharp))
    if ao: bake_vertex(ob, mb, ground, reach=reach)
    w = ob.modifiers.new("wn", 'WEIGHTED_NORMAL'); w.keep_sharp = True; w.weight = 80; w.mode = 'FACE_AREA'
    return ob

def write_glb(path, objs, extras=None):
    bpy.ops.object.select_all(action='DESELECT')
    for o in objs: o.hide_set(False); o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]; tmp = TMP + "/_" + os.path.basename(path)
    bpy.ops.export_scene.gltf(filepath=tmp, export_format='GLB', use_selection=True, export_apply=True, export_yup=True, export_materials='EXPORT', export_vertex_color='ACTIVE', export_animations=False, export_extras=False)
    d = open(tmp, "rb").read(); n = struct.unpack("<I", d[12:16])[0]; j = json.loads(d[20:20 + n]); bn = d[20 + n + 8:]; sets = json.load(open(TEXR + "/sets.json"))
    imgs, tex = [], {}
    def T_(f):
        if f not in tex: tex[f] = len(imgs); imgs.append(dict(uri=f"../../textures/roof/{f}", name=f.rsplit(".", 1)[0]))
        return dict(index=tex[f])
    names = [m["name"] for m in j.get("materials", [])]; out = []
    for nm in names:
        base = nm.split(".")[0]; s, tint, ro, me_, op = MATS[base]; c = lin(*tint) + [op.get("alpha", 1.)]; p = dict(baseColorFactor=c, roughnessFactor=ro, metallicFactor=me_); m = dict(name="roof_" + base, pbrMetallicRoughness=p, doubleSided=bool(op.get("two")))
        if s: q = sets[s]; p["baseColorTexture"] = T_(q["color"]); p["metallicRoughnessTexture"] = T_(q["orm"]); m["normalTexture"] = T_(q["normal"]); m["occlusionTexture"] = T_(q["orm"])
        if "cut" in op: m["alphaMode"] = "MASK"; m["alphaCutoff"] = op["cut"]
        if "alpha" in op: m["alphaMode"] = "BLEND"
        if "emit" in op: m["emissiveFactor"] = lin(*op["emit"]); m.update(dict(emissiveTexture=T_(op["emtex"])) if "emtex" in op else {}); m["extensions"] = dict(KHR_materials_emissive_strength=dict(emissiveStrength=op["es"])); j.setdefault("extensionsUsed", []); j["extensionsUsed"] += [] if "KHR_materials_emissive_strength" in j["extensionsUsed"] else ["KHR_materials_emissive_strength"]
        out.append(m)
    j["materials"] = out
    if imgs: j["images"] = imgs; j["samplers"] = [dict(magFilter=9729, minFilter=9987, wrapS=10497, wrapT=10497)]; j["textures"] = [dict(source=i, sampler=0) for i in range(len(imgs))]
    js = json.dumps(j, separators=(",", ":")).encode(); js += b" " * (-len(js) % 4)
    with open(path + ".part", "wb") as f: f.write(struct.pack("<4sII", b"glTF", 2, 28 + len(js) + len(bn)) + struct.pack("<I4s", len(js), b"JSON") + js + struct.pack("<I4s", len(bn), b"BIN\0") + bn)
    os.replace(path + ".part", path); os.remove(tmp)

def finish(mb, extra=(), **kw):
    """extra = [(RB, object name, origin)] separate nodes"""
    bad = [b for b in check_closed(mb, False) if b[0] not in ("sheet", "cloth")]
    if bad: print("   OPEN/INVERTED", mb.name, bad[:6])
    V = mb.verts(); ob = to_obj(mb, **kw); objs = [ob]; tri = sum(len(p.vertices) - 2 for p in ob.data.polygons)
    for e, nm, org in extra:
        o = to_obj(e, nm, ground=False); o.location = org; objs.append(o); tri += e.tri_count()
    c = [col_box(f"c{i}", k[1], k[2], k[3]) if k[0] == 'b' else col_hull(f"c{i}", k[1]) for i, k in enumerate(mb.cols)]
    write_glb(f"{ROOF}/{mb.name}.glb", objs + c)
    for o in objs + c: bpy.data.objects.remove(o, do_unlink=True)
    lo, hi = V.min(0), V.max(0); r = dict(tris=tri, mats=sorted(set(mb.FM)), x=[round(float(lo[0]), 2), round(float(hi[0]), 2)], y=[round(float(lo[2]), 2), round(float(hi[2]), 2)], z=[round(float(-hi[1]), 2), round(float(-lo[1]), 2)], cols=len(c))
    print(f"{mb.name:20s} tris {tri:5d} x{r['x']} y{r['y']} z{r['z']} mats {len(r['mats'])} cols {len(c)}", flush=True); return r
