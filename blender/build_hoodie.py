"""Hoodie character: body (character_hoodie.py) + clothes (outfit_hoodie.py) + animations -> assets/models/player_hoodie.glb
Usage: python3 build_hoodie.py [--rebake] [--size=1024] [--nobake] [--static]
  PLAYER_OUT=...   export somewhere else (then player_hoodie.blend is not written)
  --rebake         paint all textures again (about 10 minutes); otherwise the ones in textures_hoodie/ are used
  --size=N         largest texture size while testing (default 4096)
  HOODIE_TEX=... other folder for the painted textures (tests)
  --static         no animations (fast look at the mesh)"""
import sys, os, json
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import bpy
import numpy as np
import rig_spec
rig_spec.use_cloth_set("hoodie")                 # before animations.py is imported: it lists the cloth bones
import character_hoodie as ch, outfit_hoodie as of, cargo_hoodie as cg, bakekit
from character_hoodie import Piece, triangulate, vnormals
OUT = os.environ.get("PLAYER_OUT") or os.path.join(HERE, "..", "assets", "models", "player_hoodie.glb")
ARG = lambda k, d=None: next((a.split("=", 1)[1] for a in sys.argv if a.startswith("--" + k + "=")), d)
SETS = {"Skin": 4096, "Hands": 4096, "Hoodie": 4096, "Trousers": 4096, "Shoes": 2048, "Hair": 2048}


def skin_parts():
    V, F, U, at = ch.head_piece(); T, TU = triangulate(V, F, U); hw = at["hw"]; z = V[:, 2]
    head = Piece(V, T, TU, {"Head": hw[:, 0], "Neck": hw[:, 1], "Chest": np.maximum(hw[:, 2], 1e-4)}, "Skin", "head"); eyes = [ch.eye_piece(1), ch.eye_piece(-1)]; out = [ch.reduce(head, .48)] + eyes; H = {}
    for s, sub in (("L", 1), ("R", 1)):
        H[s] = ch.hand_piece(s, sub); v, f, u, a = H[s]; t, tu = triangulate(v, f, u); k = ch.ss(.695, .730, np.abs(v[:, 0])); out.append(ch.reduce(Piece(v, t, tu, {"Hand." + s: k, "LowerArm." + s: 1 - k}, "Hands", "hand" + s), .5))
    hair = ch.hair_cards(V, T, hw); out.append(hair); return out, (V, F, U, at), eyes, H


def tuck_neck(p, h):
    """The skin below the hood seam moves exactly like the hoodie above it and keeps its distance, so it never comes through."""
    from scipy.spatial import cKDTree
    V = p.V.copy(); z = V[:, 2]; q = np.hypot(V[:, 0], V[:, 1] - .018); zone = z < 1.56; t = np.maximum(ch.ss(1.545, 1.508, z), ch.ss(.080, .100, q)) * zone
    lw = of.nearest_weights(V, h.V, h.W, 6); n = len(V); p.W = {b: p.W.get(b, np.zeros(n)) * (1 - t) + lw.get(b, np.zeros(n)) * t for b in set(p.W) | set(lw)}
    T, = triangulate(h.V, h.F); N = vnormals(h.V, T); d, i = cKDTree(h.V).query(V); dist = ((V - h.V[i]) * N[i]).sum(1); m = zone & (q > .070) & (d < .06); V[m] -= N[i][m] * np.clip(dist[m] + .014, 0, .03)[:, None]; p.V = V
    k = ~((z[p.T] < 1.474).all(1) | ((q[p.T] > .118).all(1) & zone[p.T].all(1))); p.T, p.UV = p.T[k], p.UV[k]; used, inv = np.unique(p.T, return_inverse=True); p.T = inv.reshape(-1, 3); p.V = p.V[used]; p.W = {b: w[used] for b, w in p.W.items()}; p.attr = {a: x[used] for a, x in p.attr.items()}; return p


def garment_parts():
    return of.build_parts(rig_spec)


def body_occluders(top, low, sh):
    V, F, c, hw = of.body_faces(); f = F[(c[:, 2] < 1.60) & (np.abs(c[:, 0]) < .70) & (c[:, 2] > .12)]; Vs, Ts = [V], [triangulate(V, f)[0]]; o = len(V)
    for g in top + low + sh + [of.mirror(x) for x in sh]:
        if g.kind in ("cord", "bandana", "eyelet", "eyelets", "lace", "anklecord", "button", "lock"): continue
        Vs.append(g.V); Ts.append(triangulate(g.V, g.F)[0] + o); o += len(g.V)
    return np.concatenate(Vs), np.concatenate(Ts)


def paint(skin, head, eyes, H, top, low, sh, S, only=None):
    cap = int(ARG("size", 4096)); sz = lambda k: min(SETS[k], cap); os.makedirs(ch.OUT_TEX, exist_ok=True); want = lambda k: only is None or k in only
    occ = body_occluders(top, low, sh) if any(want(k) for k in ("Skin", "Hoodie", "Trousers", "Shoes")) else None
    if want("Hair"): ch.paint_hair(sz("Hair"))
    if want("Skin"):
        V, F, U, at = head; T, = triangulate(V, F); hv = [p for p in skin if p.name == "hair"][0]
        ao = ch.ao_vertices(V, T, occ=(np.concatenate([g.V for g in top[:3]]), np.concatenate([triangulate(g.V, g.F)[0] + o for g, o in zip(top[:3], np.cumsum([0] + [len(g.V) for g in top[:2]]))])), rays=64, dist=.09); ch.paint_head(V, F, U, at, eyes, sz("Skin"), ao=ao)
    if want("Hands"): ch.paint_hands(H["L"], H["R"], sz("Hands"))
    if want("Hoodie"): of.paint_hoodie(top, S["Hoodie"], sz("Hoodie"), occ)
    if want("Trousers"): cg.paint_trousers(low, S["Trousers"], sz("Trousers"), occ)
    if want("Shoes"): of.paint_shoes(sh, S["Shoes"], sz("Shoes"), occ)


def have(k):
    return all(os.path.exists(os.path.join(ch.OUT_TEX, f"{k}_{p}.{'png' if (k, p) == ('Hair', 'color') else 'jpg'}")) for p in ("color", "orm", "normal"))


def material(name):
    p = {k: os.path.join(ch.OUT_TEX, f"{name}_{k}.jpg") for k in ("color", "orm", "normal")}
    if name == "Hair": p["color"] = p["color"][:-3] + "png"
    m = bakekit.textured_material("Player_" + name, p)
    if name == "Hair":                              # alpha scissor in the game (glTF alphaMode MASK), visible from both sides
        m.use_backface_culling = False; nt = m.node_tree; b = nt.nodes["Principled BSDF"]; im = next(n for n in nt.nodes if n.type == "TEX_IMAGE" and "color" in n.image.filepath); im.image.alpha_mode = "CHANNEL_PACKED"
        r = nt.nodes.new("ShaderNodeMath"); r.operation = "GREATER_THAN"; r.inputs[1].default_value = .38; nt.links.new(im.outputs["Alpha"], r.inputs[0]); nt.links.new(r.outputs[0], b.inputs["Alpha"])
    return m


def weld_normals(V, N):
    """Parts that meet edge to edge (hood and lining, hem and its inside) share their normals, so no line shows."""
    k, i = np.unique(np.round(V * 2e4).astype(np.int64), axis=0, return_inverse=True); i = i.reshape(-1); S = np.zeros((len(k), 3)); np.add.at(S, i, N); S = S[i]; l = np.linalg.norm(S, axis=1); S /= np.maximum(l, 1e-9)[:, None]
    return np.where(((l > .5) & ((S * N).sum(1) > .2))[:, None], S, N)


def assemble(arm, pieces, name="PlayerMesh"):
    sets = list(SETS); Vs, Ts, Us, Ns, mi, W = [], [], [], [], [], {}; o = 0
    for p in pieces:
        n = len(p.V); N = p.attr["normals"] if "normals" in p.attr else vnormals(p.V, p.T); Vs.append(p.V); Ts.append(p.T + o); Us.append(p.UV); Ns.append(N); mi += [sets.index(p.mat)] * len(p.T)
        for b, w in p.W.items(): W.setdefault(b, []).append((o, w))
        o += n
    V, T, U, N = (np.concatenate(x) for x in (Vs, Ts, Us, Ns)); N = weld_normals(V, N); ok = (T[:, 0] != T[:, 1]) & (T[:, 1] != T[:, 2]) & (T[:, 0] != T[:, 2])
    ok &= np.linalg.norm(np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]]), axis=1) > 1e-12; T, U, mi = T[ok], U[ok], np.array(mi)[ok]
    me = bpy.data.meshes.new(name); me.from_pydata([tuple(v) for v in V], [], [tuple(map(int, t)) for t in T]); me.uv_layers.new(name="UVMap").data.foreach_set("uv", U.astype(np.float32).reshape(-1)); assert len(me.polygons) == len(T)
    me.polygons.foreach_set("use_smooth", [True] * len(T))
    for k in sets: me.materials.append(material(k))
    me.polygons.foreach_set("material_index", mi.astype(np.int32)); me.normals_split_custom_set_from_vertices([tuple(x) for x in N]); ob = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(ob)
    bones = {b.name for b in arm.data.bones}; names = sorted(W); M = np.zeros((len(V), len(names)))
    for j, b in enumerate(names):
        assert b in bones, "unknown bone " + b
        for a, w in W[b]: M[a:a + len(w), j] += w
    t = np.sort(M, 1)[:, -4][:, None]; M = np.where(M >= np.maximum(t, 1e-4), M, 0); s = M.sum(1); assert s.min() > .05, ("unweighted vertex", int(s.argmin())); M /= s[:, None]
    for j, b in enumerate(names):
        g = ob.vertex_groups.new(name=b)
        for i in np.where(M[:, j] > 0)[0]: g.add([int(i)], float(M[i, j]), "REPLACE")
    ob.parent = arm; ob.modifiers.new("Armature", "ARMATURE").object = arm
    cnt = {k: int((mi == i).sum()) for i, k in enumerate(sets)}; print("triangles", len(T), cnt, "vertices", len(V)); return ob


def build_character(only=None, rebake=False):
    """Returns (armature, mesh object) in a fresh scene, textured."""
    skin, head, eyes, H = skin_parts(); top, low, sh = garment_parts(); S = {"Hoodie": of.pack(top, None), "Trousers": of.pack(low, None), "Shoes": of.pack(sh, None)}; print("atlas size mm", {k: round(v) for k, v in S.items()})
    need = [k for k in SETS if rebake and (only is None or k in only) or not have(k)]
    if need: print("painting", need); paint(skin, head, eyes, H, top, low, sh, S, need)
    tuck_neck(skin[0], top[0]); pieces = list(skin)
    for k, gs in (("Hoodie", top), ("Trousers", low), ("Shoes", sh + [of.mirror(x) for x in sh])):
        for g in gs: T, U = triangulate(g.V, g.F, g.UV); pieces.append(Piece(g.V, T, U, g.W, k, g.kind))
    bpy.ops.wm.read_factory_settings(use_empty=True); arm = rig_spec.build_armature(); return arm, assemble(arm, pieces)


def main():
    only = ARG("only"); arm, ob = build_character(only.split(",") if only else None, "--rebake" in sys.argv)
    if "--static" in sys.argv:
        bpy.ops.object.select_all(action="SELECT"); bpy.ops.export_scene.gltf(filepath=OUT, export_format="GLB", use_selection=True, export_tangents=False); return
    import animations
    animations.build_all(arm); kw = dict(animations.export_settings()); kw["filepath"] = OUT; kw["export_image_format"] = "AUTO"; bpy.ops.object.select_all(action="DESELECT"); bpy.ops.export_scene.gltf(**kw)
    if hasattr(animations, "postprocess_glb"): animations.postprocess_glb(OUT)
    print(os.path.basename(OUT), round(os.path.getsize(OUT) / 1e6, 1), "MB", "bones", len(arm.data.bones), "clips", len(arm.animation_data.nla_tracks))
    if not os.environ.get("PLAYER_OUT"): bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, "player_hoodie.blend"), compress=True)


if __name__ == "__main__":
    main()
