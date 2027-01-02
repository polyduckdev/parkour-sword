"""Cloth simulation of a tarpaulin dropped over a pile; result is used directly as the low-poly mesh."""
import sys; sys.path.insert(0, "/home/claude/game/blender")
from roof_common import *
bpy.ops.wm.read_factory_settings(use_empty=True); sc = bpy.context.scene; n = 40; SZ = 2.75
def box(c, s, rz=0):
    V, F, K = cbox_geo(s[0] / 2, s[1] / 2, s[2] / 2, .03); me = bpy.data.meshes.new("b"); me.from_pydata(xform(T(*c) @ R('z', rz), V).tolist(), [], F); me.validate(); o = bpy.data.objects.new("b", me); sc.collection.objects.link(o); m = o.modifiers.new("c", 'COLLISION'); o.collision.thickness_outer = .012; o.collision.cloth_friction = 12
box((-.28, .02, .40), (.95, .84, .80), 4); box((.44, -.05, .30), (.62, .90, .60), -5); box((.35, .15, .68), (.40, .34, .17), 20); box((0, 0, -.05), (8, 8, .1))
V = [(-SZ / 2 + SZ * i / n + .02, (-SZ / 2 + SZ * j / n) * .90, .95 + .02 * math.sin(i * .9) * math.sin(j * .7)) for i in range(n + 1) for j in range(n + 1)]; F = [(i * (n + 1) + j, (i + 1) * (n + 1) + j, (i + 1) * (n + 1) + j + 1, i * (n + 1) + j + 1) for i in range(n) for j in range(n)]
me = bpy.data.meshes.new("t"); me.from_pydata(V, [], F); o = bpy.data.objects.new("t", me); sc.collection.objects.link(o); m = o.modifiers.new("cl", 'CLOTH'); s = m.settings; s.quality = 6; s.mass = .35; s.tension_stiffness = 30; s.compression_stiffness = 30; s.bending_stiffness = .25; s.air_damping = 2; m.collision_settings.collision_quality = 3; m.collision_settings.use_self_collision = True; m.collision_settings.self_distance_min = .008; m.collision_settings.distance_min = .010; m.point_cache.frame_end = 90
for f in range(1, 91): sc.frame_set(f)
e = o.evaluated_get(bpy.context.evaluated_depsgraph_get()); q = np.array([v.co[:] for v in e.to_mesh().vertices]); q[:, 2] = np.maximum(q[:, 2], .004); print("bbox", q.min(0), q.max(0))
G = q.reshape(n + 1, n + 1, 3); k = lambda t: int(round(t * n)); ropes = []
for a in (.34, .66): L = G[k(a)].copy(); L[:, 2] += .009; ropes.append(L[3:-3:1][:35])
for a in (.36, .62): L = G[:, k(a)].copy(); L[:, 2] += .009; ropes.append(L[3:-3:1][:35])
np.savez(TMP + "/tarp.npz", V=q, n=n, size=SZ, ropes=np.array(ropes))
