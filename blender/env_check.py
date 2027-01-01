"""Re-import every exported glb in a fresh scene and verify it.  python3 env_check.py [names...]"""
import bpy, bmesh, sys, os, json, struct, math
import numpy as np
sys.path.insert(0, "/home/claude/game/blender")
MODELS = "/home/claude/game/assets/models"
NOMINAL = {  # visual bbox size (x, y, z) in Blender axes, tolerance for decoration
    "floor_tile": (20, 20, 0.5), "wallrun_wall": (14, 1, 6), "pillar": (1.5, 1.5, 8), "ramp": (4, 8, 2), "beam": (8, 0.4, 0.4),
    "crate": (1, 1, 1), "block_1": (4, 4, 1), "block_2": (4, 4, 2), "block_3": (4, 4, 3), "block_4": (4, 4, 4),
    "wall_050": (6, 1, 0.5), "wall_100": (6, 1, 1.0), "wall_150": (6, 1, 1.5), "wall_200": (6, 1, 2.0),
    "wall_250": (6, 1, 2.5), "wall_300": (6, 1, 3.0), "wall_400": (6, 1, 4.0), "wall_600": (6, 1, 6.0),
    "dummy": None, "house": None,
}
SUF = "-convcolonly"


def mesh_data(ob):
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bm.transform(ob.matrix_world)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    V = np.array([v.co[:] for v in bm.verts])
    F = [[v.index for v in f.verts] for f in bm.faces]
    closed = all(len(e.link_faces) == 2 for e in bm.edges)
    planes = []
    for f in bm.faces:
        n = np.array(f.normal[:]); d = float(n @ np.array(f.verts[0].co[:]))
        planes.append((n, d))
    bm.free()
    c = V.mean(0)
    pl = []
    for n, d in planes:
        if n @ c > d:
            n, d = -n, -d
        pl.append((n, d))
    convex = all(float((V @ n - d).max()) < 1e-4 for n, d in pl)
    return V, F, closed, convex, pl


def inside(pl, P, eps=1e-6):
    """P: Nx3 -> bool mask of points strictly inside convex planes"""
    m = np.ones(len(P), bool)
    for n, d in pl:
        m &= (P @ n - d) < -eps
    return m


def check(name):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    path = f"{MODELS}/{name}.glb"
    bpy.ops.import_scene.gltf(filepath=path)
    raw = open(path, "rb").read()
    j = json.loads(raw[20:20 + struct.unpack("<I", raw[12:16])[0]])
    vis = [o for o in bpy.context.scene.objects if o.type == 'MESH' and not o.name.endswith(SUF)]
    col = [o for o in bpy.context.scene.objects if o.type == 'MESH' and o.name.endswith(SUF)]
    other = [o.name for o in bpy.context.scene.objects if o.type != 'MESH']
    tris = 0
    lo = np.full(3, 1e9); hi = np.full(3, -1e9)
    open_edges = 0
    for o in vis:
        o.data.calc_loop_triangles()
        tris += len(o.data.loop_triangles)
        V, F, closed, convex, pl = mesh_data(o)
        lo = np.minimum(lo, V.min(0)); hi = np.maximum(hi, V.max(0))
        bm = bmesh.new(); bm.from_mesh(o.data); bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
        open_edges += sum(1 for e in bm.edges if len(e.link_faces) == 1)
        bm.free()
    ok = True
    print(f"\n=== {name}.glb  {len(raw) / 1024:.0f} KB")
    print(f"  visual objects: {[o.name for o in vis]}  triangles: {tris}  boundary(open) edges: {open_edges}")
    print(f"  visual bbox: min {lo.round(3).tolist()} max {hi.round(3).tolist()} size {(hi - lo).round(3).tolist()}")
    mats = [m["name"] for m in j.get("materials", [])]
    ds = [m["name"] for m in j.get("materials", []) if m.get("doubleSided")]
    print(f"  materials ({len(mats)}): {mats}")
    print(f"  images: {[(i.get('name'), i.get('mimeType')) for i in j.get('images', [])]}  doubleSided: {ds}")
    if other:
        print("  non-mesh objects:", other)
    nom = NOMINAL.get(name)
    if nom:
        size = hi - lo
        zmin_exp = -0.5 if name == "floor_tile" else 0.0
        top_exp = 0.0 if name == "floor_tile" else nom[2]
        good = abs(lo[2] - zmin_exp) < 1e-4 and abs(hi[2] - top_exp) < 1e-4 and all(-1e-4 <= size[i] - nom[i] <= 0.061 for i in (0, 1)) \
            and abs((lo[0] + hi[0]) / 2) < 0.02 and abs((lo[1] + hi[1]) / 2) < 0.02
        print(f"  nominal {nom}: {'OK' if good else 'MISMATCH'} (sits on z={lo[2]:.4f}, top z={hi[2]:.4f}, overhang x {size[0] - nom[0]:+.3f} y {size[1] - nom[1]:+.3f})")
        ok &= good
    else:
        print(f"  sits on z={lo[2]:.4f}")
        ok &= abs(lo[2]) < 1e-4
    if open_edges:
        ok = False
    shapes = {}
    for o in col:
        V, F, closed, convex, pl = mesh_data(o)
        shapes[o.name] = (V, pl)
        good = closed and convex
        ok &= good
        print(f"  col {o.name:38s} verts {len(V):3d} convex={convex} closed={closed} bbox {V.min(0).round(3).tolist()} .. {V.max(0).round(3).tolist()}" + ("" if good else "  <-- BAD"))
    if nom and col:
        V = np.concatenate([s[0] for s in shapes.values()])
        clo, chi = V.min(0), V.max(0)
        want_lo = np.array([-nom[0] / 2, -nom[1] / 2, -0.5 if name == "floor_tile" else 0.0])
        want_hi = np.array([nom[0] / 2, nom[1] / 2, 0.0 if name == "floor_tile" else nom[2]])
        good = np.allclose(clo, want_lo, atol=1e-4) and np.allclose(chi, want_hi, atol=1e-4)
        print(f"  collision bbox == nominal box: {'OK' if good else 'MISMATCH'}; visual beyond collision: {np.maximum(hi - chi, clo - lo).round(3).tolist()}")
        ok &= good
    if name == "dummy":
        print(f"  collision meshes: {len(col)} (must be 0)  height {hi[2]:.3f}  tris in 8k-25k: {8000 <= tris <= 25000}")
        ok &= len(col) == 0 and 8000 <= tris <= 25000
    if name == "house":
        ok &= house_checks(shapes, tris)
    print("  RESULT:", "PASS" if ok else "FAIL")
    return ok, tris, lo, hi


def house_checks(shapes, tris):
    ok = 60000 <= tris <= 220000
    print(f"  tris in 60k-220k: {ok}")
    walk = ("col_floor", "col_door_ramp")
    sol = {k: v for k, v in shapes.items() if not any(k.startswith(w) for w in walk)}

    def blocked(P):
        m = np.zeros(len(P), bool)
        who = set()
        for k, (V, pl) in sol.items():
            mm = inside(pl, P)
            if mm.any():
                who.add(k)
            m |= mm
        return m, who
    # clear width of the doorway inside the wall thickness (y -3.5..-3.2)
    xs = np.arange(-1.5, 1.5001, 0.005)
    wmin = 1e9; 
    for y in np.arange(-3.49, -3.2, 0.03):
        for z in np.arange(0.06, 2.2, 0.05):
            P = np.stack([xs, np.full_like(xs, y), np.full_like(xs, z)], 1)
            m, _ = blocked(P)
            i0 = len(xs) // 2
            if m[i0]:
                wmin = 0; continue
            l = i0
            while l > 0 and not m[l - 1]:
                l -= 1
            r = i0
            while r < len(xs) - 1 and not m[r + 1]:
                r += 1
            wmin = min(wmin, xs[r] - xs[l])
    zs = np.arange(0.05, 3.5, 0.005)
    hmin = 1e9
    for y in np.arange(-3.49, -3.2, 0.03):
        for x in np.arange(-0.55, 0.551, 0.11):
            P = np.stack([np.full_like(zs, x), np.full_like(zs, y), zs], 1)
            m, _ = blocked(P)
            top = zs[np.argmax(m)] if m.any() else 99
            hmin = min(hmin, top)
    print(f"  DOORWAY clearance from collision: clear width {wmin:.3f} m (x centred), lintel underside z={hmin:.3f} m => clear height {hmin - 0.04:.3f} m above the 0.04 floor")
    ok &= wmin >= 1.19 and hmin - 0.04 >= 2.19
    # capsule sweep r=0.35 h=1.8 through the door, along x = -0.25, 0, 0.25
    r, h = 0.35, 1.8
    pts = []
    for a in np.linspace(0, 2 * np.pi, 24, endpoint=False):
        for zz in np.linspace(r, h - r, 8):
            pts.append((r * math.cos(a), r * math.sin(a), zz))
        for b in np.linspace(0.1, np.pi / 2, 5):
            pts.append((r * math.cos(a) * math.cos(b), r * math.sin(a) * math.cos(b), h - r + r * math.sin(b)))
            pts.append((r * math.cos(a) * math.cos(b), r * math.sin(a) * math.cos(b), r - r * math.sin(b)))
    pts = np.array(pts)
    hits = set(); nhit = 0
    for x in (-0.25, 0.0, 0.25):
        for y in np.arange(-7.0, 0.5, 0.05):
            fz = 0.0 if y < -3.78 else (0.04 if y > -3.5 else 0.04 * (y + 3.78) / 0.28)
            P = pts + np.array((x, y, fz + 0.02))
            m, who = blocked(P)
            if m.any():
                nhit += 1; hits |= who
    print(f"  capsule (r=0.35, h=1.8) walking y=-7 -> 0.5 at x=-0.25/0/0.25: blocked positions {nhit} {sorted(hits)}")
    ok &= nhit == 0
    # interior free space: standing capsule on a 0.5 m grid inside the room
    free = 0; tot = 0; blockers = set()
    for x in np.arange(-3.8, 3.81, 0.4):
        for y in np.arange(-2.8, 2.81, 0.4):
            m, who = blocked(pts + np.array((x, y, 0.06)))
            tot += 1; free += 0 if m.any() else 1; blockers |= who
    print(f"  interior standing positions free: {free}/{tot}; interior blockers: {sorted(blockers)}")
    # roof planes: sample the collision top along both slopes
    V = np.concatenate([shapes[k][0] for k in shapes if k.startswith("col_roof")])
    print(f"  roof collision: eave z={V[np.abs(np.abs(V[:,1]) - np.abs(V[:,1]).max()) < 0.05][:,2].max():.3f} ridge z={V[:,2].max():.3f} y extent +-{np.abs(V[:,1]).max():.3f} x extent +-{np.abs(V[:,0]).max():.3f}")
    return ok


if __name__ == "__main__":
    names = sys.argv[1:] or list(NOMINAL)
    res = {}
    for n in names:
        if not os.path.exists(f"{MODELS}/{n}.glb"):
            print("MISSING", n); res[n] = (False, 0, None, None); continue
        res[n] = check(n)
    print("\n==== SUMMARY")
    for n, (ok, tris, lo, hi) in res.items():
        print(f"{n:14s} {'PASS' if ok else 'FAIL'}  tris {tris:7d}  bbox {None if lo is None else lo.round(3).tolist()} .. {None if hi is None else hi.round(3).tolist()}")
