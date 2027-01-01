"""Re-import every delivered glb in an empty scene, print the facts, check topology and UVs, write weapons.json."""
import bpy, bmesh, json, os, sys, numpy as np
M = '/home/claude/game/assets/models'; info = []
def facts(f):
    bpy.ops.wm.read_factory_settings(use_empty=True); bpy.ops.import_scene.gltf(filepath=f); print('\n##', os.path.basename(f), '%.2f MB' % (os.path.getsize(f) / 1e6))
    for o in bpy.data.objects:
        me = o.data; me.calc_loop_triangles(); co = np.array([o.matrix_world @ v.co for v in me.vertices]); lo, hi = co.min(0), co.max(0)
        bm = bmesh.new(); bm.from_mesh(me); bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6); bad = sum(1 for e in bm.edges if not e.is_manifold); inc = sum(1 for e in bm.edges if e.is_manifold and not e.is_contiguous)
        vol = []                                                    # signed volume of every shell: must be positive
        seen = set()
        for f0 in bm.faces:
            if f0 in seen: continue
            st = [f0]; seen.add(f0); s = 0
            while st:
                q = st.pop(); a, b, c = (v.co for v in q.verts[:3]); s += a.dot(b.cross(c)) / 6
                for e in q.edges:
                    for g in e.link_faces:
                        if g not in seen: seen.add(g); st.append(g)
            vol.append(s)
        bm.free()
        px = 1024; cnt = np.zeros((px, px), np.uint8); uv = np.empty(len(me.loops) * 2, np.float32); me.uv_layers[0].data.foreach_get('uv', uv); uv = uv.reshape(-1, 2); n = 0
        for t in me.loop_triangles:                                  # UV overlap by rasterising texel centres
            p = uv[list(t.loops)] * px; x0, y0 = np.floor(p.min(0)).astype(int); x1, y1 = np.ceil(p.max(0)).astype(int); X, Y = np.meshgrid(np.arange(x0, x1) + .5, np.arange(y0, y1) + .5); d = lambda a, b: (b[0] - a[0]) * (Y - a[1]) - (b[1] - a[1]) * (X - a[0]); q = np.stack([d(p[0], p[1]), d(p[1], p[2]), d(p[2], p[0])]); m = (q > 1e-4).all(0) | (q < -1e-4).all(0); cnt[y0:y1, x0:x1][m[:px - y0, :px - x0]] += 1
        print(f'  {o.name}: parent={o.parent.name if o.parent else None} loc={tuple(round(v, 4) for v in o.location)} scale={tuple(round(v, 3) for v in o.scale)} tris={len(me.loop_triangles)} verts={len(me.vertices)} bbox={np.round(lo, 4).tolist()}..{np.round(hi, 4).tolist()} mats={[m.name for m in me.materials]}')
        print(f'     open edges={bad} flipped edges={inc} shells={len(vol)} inside-out shells={sum(v <= 0 for v in vol)} uv range {uv.min():.3f}..{uv.max():.3f} overlapping texels={(cnt > 1).sum()} uv use={100 * (cnt > 0).mean():.0f}%')
        if 'weapons' in f:
            grip = co[np.abs(co[:, 2]) < .03]; r = np.hypot(grip[:, 0], grip[:, 1]).max() if len(grip) and np.hypot(grip[:, 0], grip[:, 1]).max() < .03 else None
            info.append(dict(name=o.name, length=round(float(hi[2] - lo[2]), 4), tip=round(float(hi[2]), 4), triangles=len(me.loop_triangles)))
    for i in bpy.data.images:
        if i.size[0]: print('     image', i.name, tuple(i.size), i.file_format)
w = [f'{M}/weapons/{n}.glb' for n in ('longsword', 'katana', 'falchion', 'rapier', 'gladius')] + [f'{M}/phone.glb']
for f in w:
    if os.path.exists(f): facts(f)
    else: print('MISSING', f)
json.dump(dict(weapons=info), open(f'{M}/weapons/weapons.json', 'w'), indent=2); print(json.dumps(info))
