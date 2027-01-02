"""Procedural Cycles materials + UV unwrap + texture baking shared by character.py, sword.py and knife.py.

Workflow:  proc_material() for every material slot  ->  uv_unwrap()  ->  bake()  ->  apply_baked()
Each procedural material is driven by ONE height field (weave / grain+creases / scratches+pits); the tangent normal
is baked from that height field, and colour, roughness and occlusion are derived from the same field so they agree.
Result: one glTF-ready material per texture set (base colour, tangent normal, occlusion/roughness/metallic JPEGs).
"""
import bpy, bmesh, os, math, json
import numpy as np

# ------------------------------------------------------------------------------------------------ node helpers

def _n(nt, typ, **props):
    nd = nt.nodes.new(typ)
    for k, v in props.items():
        setattr(nd, k, v)
    return nd


def _rgb(nt, c):
    nd = _n(nt, "ShaderNodeRGB"); nd.outputs[0].default_value = (c[0], c[1], c[2], 1)
    return nd.outputs[0]


def _set(nt, sock, v):
    if isinstance(v, (int, float)):
        sock.default_value = v
    elif isinstance(v, (tuple, list)):
        sock.default_value = v if len(v) == len(sock.default_value) else (*v, 1)
    else:
        nt.links.new(v, sock)


def _math(nt, op, a, b=None, c=None, clamp=False):
    nd = _n(nt, "ShaderNodeMath", operation=op, use_clamp=clamp)
    _set(nt, nd.inputs[0], a)
    if b is not None:
        _set(nt, nd.inputs[1], b)
    if c is not None:
        _set(nt, nd.inputs[2], c)
    return nd.outputs[0]


def _mix(nt, fac, a, b, blend="MIX"):
    nd = _n(nt, "ShaderNodeMix", data_type="RGBA", blend_type=blend)
    nd.clamp_factor = True
    _set(nt, nd.inputs[0], fac); _set(nt, nd.inputs[6], a); _set(nt, nd.inputs[7], b)
    return nd.outputs[2]


def _scale_col(nt, col, f):
    """colour * scalar (socket or float)"""
    nd = _n(nt, "ShaderNodeMix", data_type="RGBA", blend_type="MULTIPLY")
    nd.inputs[0].default_value = 1.0
    _set(nt, nd.inputs[6], col)
    comb = _n(nt, "ShaderNodeCombineColor")
    for i in range(3):
        _set(nt, comb.inputs[i], f)
    nt.links.new(comb.outputs[0], nd.inputs[7])
    return nd.outputs[2]


def _coords(nt, scale=(1, 1, 1)):
    tc = _n(nt, "ShaderNodeTexCoord")
    mp = _n(nt, "ShaderNodeMapping")
    mp.inputs["Scale"].default_value = scale
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    return mp.outputs["Vector"]


def _noise(nt, vec, scale, detail=3.0, rough=0.55):
    nd = _n(nt, "ShaderNodeTexNoise")
    nd.inputs["Scale"].default_value = scale; nd.inputs["Detail"].default_value = detail; nd.inputs["Roughness"].default_value = rough
    nt.links.new(vec, nd.inputs["Vector"])
    return nd.outputs[0]


def _voronoi(nt, vec, scale, feature="F1"):
    nd = _n(nt, "ShaderNodeTexVoronoi", feature=feature)
    nd.inputs["Scale"].default_value = scale
    nt.links.new(vec, nd.inputs["Vector"])
    return nd.outputs["Distance"]


def _ramp(nt, x, lo, hi):
    nd = _n(nt, "ShaderNodeMapRange")
    nd.clamp = True
    _set(nt, nd.inputs[0], x); nd.inputs[1].default_value = lo; nd.inputs[2].default_value = hi
    return nd.outputs[0]


def _ao(nt, dist):
    nd = _n(nt, "ShaderNodeAmbientOcclusion", samples=8)
    nd.inputs["Distance"].default_value = dist
    return nd.outputs["AO"]


def _edge(nt, gain=10.0):
    g = _n(nt, "ShaderNodeNewGeometry")
    return _ramp(nt, g.outputs["Pointiness"], 0.5 + 0.25 / gain, 0.5 + 1.0 / gain)


def _noise_warp(nt, vec, amount):
    nd = _n(nt, "ShaderNodeTexNoise")
    nd.inputs["Scale"].default_value = 18.0
    nt.links.new(vec, nd.inputs["Vector"])
    sc = _n(nt, "ShaderNodeVectorMath", operation="SCALE"); nt.links.new(nd.outputs["Color"], sc.inputs[0]); sc.inputs["Scale"].default_value = amount
    ad = _n(nt, "ShaderNodeVectorMath", operation="ADD"); nt.links.new(vec, ad.inputs[0]); nt.links.new(sc.outputs[0], ad.inputs[1])
    return ad.outputs[0]


def proc_material(name, kind, col, rough=None):
    """Procedural material. kind: cloth | leather | glove | steel | brass | skin."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    m.use_backface_culling = True
    m.diffuse_color = (*col, 1)
    nt = m.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    P = _coords(nt)
    geo_ao = _ao(nt, 0.045)
    ao = _ramp(nt, geo_ao, 0.25, 0.95)
    edge = _edge(nt)
    base = _rgb(nt, col)
    metal = 0.0
    if kind == "cloth":
        xyz = _n(nt, "ShaderNodeSeparateXYZ"); nt.links.new(_noise_warp(nt, P, 0.010), xyz.inputs[0])
        K = 2 * math.pi / 0.0046
        u = _math(nt, "SINE", _math(nt, "MULTIPLY", _math(nt, "ADD", xyz.outputs[0], xyz.outputs[1]), K * 0.75))
        v = _math(nt, "SINE", _math(nt, "MULTIPLY", xyz.outputs[2], K))
        weave = _math(nt, "MULTIPLY_ADD", _math(nt, "MULTIPLY", u, v), 0.5, 0.5)
        big = _noise(nt, P, 9.0, 4.0)
        fib = _noise(nt, _coords(nt, (1, 1, 6)), 260.0, 3.0)
        wr = _noise(nt, _coords(nt, (1, 1, 0.35)), 38.0, 2.0)                      # soft wrinkles
        h = _math(nt, "ADD", _math(nt, "MULTIPLY", weave, 0.40), _math(nt, "ADD", _math(nt, "MULTIPLY", fib, 0.25), _math(nt, "MULTIPLY", wr, 1.1)))
        cav = _ramp(nt, h, 0.35, 1.15)                                            # 0 in the valleys of the height field
        f = _math(nt, "MULTIPLY", _math(nt, "MULTIPLY_ADD", big, 0.55, 0.70), _math(nt, "MULTIPLY_ADD", cav, 0.55, 0.50))
        c = _scale_col(nt, base, _math(nt, "MULTIPLY", f, _math(nt, "MULTIPLY_ADD", ao, 0.6, 0.4)))
        c = _mix(nt, _math(nt, "MULTIPLY", edge, 0.30), c, _scale_col(nt, base, 1.9))
        r = _math(nt, "SUBTRACT", 0.97 if rough is None else rough, _math(nt, "MULTIPLY", cav, 0.13))
        bump = (1.0, 0.0022)
    elif kind == "leather":
        grain = _voronoi(nt, P, 480.0)
        crease = _ramp(nt, _voronoi(nt, _noise_warp(nt, P, 0.010), 150.0, "DISTANCE_TO_EDGE"), 0.0, 0.035)
        big = _noise(nt, P, 14.0, 5.0)
        h = _math(nt, "ADD", _math(nt, "MULTIPLY", grain, 0.75), _math(nt, "MULTIPLY", crease, 0.22))
        cav = _ramp(nt, h, 0.10, 0.70)
        f = _math(nt, "MULTIPLY", _math(nt, "MULTIPLY_ADD", big, 0.60, 0.66), _math(nt, "MULTIPLY_ADD", cav, 0.42, 0.62))
        c = _scale_col(nt, base, _math(nt, "MULTIPLY", f, _math(nt, "MULTIPLY_ADD", ao, 0.6, 0.4)))
        wear = _math(nt, "MULTIPLY", _math(nt, "MULTIPLY", edge, 0.55), _ramp(nt, _noise(nt, P, 60.0, 4.0), 0.35, 0.7), clamp=True)
        c = _mix(nt, wear, c, _scale_col(nt, base, 2.2))
        r = _math(nt, "SUBTRACT", _math(nt, "MULTIPLY_ADD", cav, -0.22, 0.78 if rough is None else rough + 0.2), _math(nt, "MULTIPLY", wear, 0.12))
        bump = (1.0, 0.0022)
    elif kind == "glove":                       # fine, even goat leather for close-ups (needs about 0.3 mm per texel)
        pore = _ramp(nt, _voronoi(nt, _noise_warp(nt, P, 0.0012), 620.0, "DISTANCE_TO_EDGE"), 0.0, 0.16)
        fold = _ramp(nt, _voronoi(nt, _noise_warp(nt, P, 0.006), 95.0, "DISTANCE_TO_EDGE"), 0.0, 0.030)
        big = _noise(nt, P, 26.0, 4.0)
        h = _math(nt, "ADD", _math(nt, "MULTIPLY", pore, 0.16), _math(nt, "MULTIPLY", fold, 0.14))
        f = _math(nt, "MULTIPLY", _math(nt, "MULTIPLY_ADD", big, 0.40, 0.78), _math(nt, "MULTIPLY_ADD", pore, 0.16, 0.84))
        f = _math(nt, "MULTIPLY", f, _math(nt, "MULTIPLY_ADD", fold, 0.14, 0.86))
        c = _scale_col(nt, base, _math(nt, "MULTIPLY", f, _math(nt, "MULTIPLY_ADD", ao, 0.65, 0.35)))
        wear = _math(nt, "MULTIPLY", edge, 0.18)
        c = _mix(nt, wear, c, _scale_col(nt, base, 1.7))
        r = _math(nt, "SUBTRACT", _math(nt, "MULTIPLY_ADD", big, 0.14, 0.62), _math(nt, "MULTIPLY", pore, 0.08))
        cav = fold
        bump = (1.0, 0.0011)
    elif kind in ("steel", "brass"):
        metal = 1.0
        brushed = _noise(nt, _coords(nt, (30, 30, 700)), 1.0, 3.0)
        blot = _noise(nt, P, 22.0, 5.0)
        sn = _noise(nt, _coords(nt, (1.0, 1.0, 0.12)), 95.0, 2.0, 0.4)
        scratch = _math(nt, "SUBTRACT", 1.0, _ramp(nt, _math(nt, "ABSOLUTE", _math(nt, "SUBTRACT", sn, 0.5)), 0.0, 0.014))
        scratch = _math(nt, "MULTIPLY", scratch, _ramp(nt, _noise(nt, P, 18.0, 2.0), 0.42, 0.6))
        pit = _math(nt, "SUBTRACT", 1.0, _ramp(nt, _voronoi(nt, P, 330.0), 0.0, 0.26))
        pit = _math(nt, "MULTIPLY", pit, _ramp(nt, blot, 0.48, 0.66))
        dent = _noise(nt, P, 45.0, 2.0)                                            # hammer marks
        dirt = _math(nt, "MULTIPLY", _math(nt, "SUBTRACT", 1.0, ao), _math(nt, "MULTIPLY_ADD", blot, 0.8, 0.6), clamp=True)
        dirt = _math(nt, "MAXIMUM", dirt, _math(nt, "MULTIPLY", _ramp(nt, blot, 0.62, 0.80), 0.45))
        dirt = _math(nt, "MAXIMUM", dirt, _math(nt, "MULTIPLY", pit, 0.9))
        f = _math(nt, "MULTIPLY_ADD", brushed, 0.35, 0.80)
        c = _scale_col(nt, base, f)
        c = _mix(nt, _math(nt, "MULTIPLY", scratch, 0.55), c, _scale_col(nt, base, 2.1))
        c = _mix(nt, _math(nt, "MULTIPLY", edge, 0.5), c, _scale_col(nt, base, 1.9))
        c = _mix(nt, _math(nt, "MULTIPLY", dirt, 0.85), c, (0.030, 0.022, 0.016, 1) if kind == "steel" else (0.045, 0.050, 0.030, 1))
        r0 = 0.30 if rough is None else rough
        r = _math(nt, "ADD", _math(nt, "MULTIPLY_ADD", brushed, 0.22, r0), _math(nt, "MULTIPLY", dirt, 0.5), clamp=True)
        r = _math(nt, "SUBTRACT", r, _math(nt, "MULTIPLY", edge, 0.08), clamp=True)
        h = _math(nt, "SUBTRACT", _math(nt, "ADD", _math(nt, "MULTIPLY", brushed, 0.10), _math(nt, "MULTIPLY", dent, 0.9)),
                  _math(nt, "ADD", _math(nt, "MULTIPLY", scratch, 0.5), _math(nt, "MULTIPLY", pit, 1.0)))
        cav = _math(nt, "SUBTRACT", 1.0, _math(nt, "MAXIMUM", _math(nt, "MULTIPLY", scratch, 0.4), pit), clamp=True)
        bump = (0.8, 0.0012)
    else:  # skin
        big = _noise(nt, P, 30.0, 4.0)
        pores = _voronoi(nt, P, 900.0)
        f = _math(nt, "MULTIPLY", _math(nt, "MULTIPLY_ADD", big, 0.35, 0.82), _math(nt, "MULTIPLY_ADD", ao, 0.5, 0.5))
        c = _scale_col(nt, base, f)
        c = _mix(nt, _math(nt, "MULTIPLY", _ramp(nt, _noise(nt, P, 55.0, 3.0), 0.5, 0.75), 0.35), c, (0.42, 0.20, 0.16, 1))
        r = _math(nt, "MULTIPLY_ADD", pores, 0.2, 0.5 if rough is None else rough)
        h = pores
        cav = _ramp(nt, pores, 0.0, 0.4)
        bump = (0.3, 0.0008)
    bp = _n(nt, "ShaderNodeBump")
    bp.inputs["Strength"].default_value = bump[0]; bp.inputs["Distance"].default_value = bump[1]
    nt.links.new(h, bp.inputs["Height"])
    nt.links.new(bp.outputs[0], bsdf.inputs["Normal"])
    nt.links.new(c, bsdf.inputs["Base Color"])
    nt.links.new(r, bsdf.inputs["Roughness"])
    bsdf.inputs["Metallic"].default_value = metal
    # occlusion = geometric AO x cavity of the height field
    occ = _math(nt, "MULTIPLY", _ramp(nt, _ao(nt, 0.07), 0.0, 1.0), _math(nt, "MULTIPLY_ADD", cav, 0.5, 0.5), clamp=True)
    for nm, sock in (("BAKE_COLOR", c), ("BAKE_ROUGH", r), ("BAKE_AO", occ)):
        rr = _n(nt, "NodeReroute", name=nm, label=nm)
        nt.links.new(sock, rr.inputs[0])
    m["bk_metal"] = metal
    return m


# ------------------------------------------------------------------------------------------------ UVs

def geo_signature(obj):
    me = obj.data
    co = np.empty(len(me.vertices) * 3, dtype=np.float64)
    me.vertices.foreach_get("co", co)
    return {"loops": len(me.loops), "verts": len(me.vertices), "sum": round(float(np.abs(co).sum()), 4)}


def uv_unwrap(obj, set_slots, cache=None, margin=0.0016):
    """Smart-project every texture set (list of material slot index lists) into its own 0..1 square (no overlaps).
    Returns True when the UVs came from the cache."""
    me = obj.data
    if not me.uv_layers:
        me.uv_layers.new(name="UVMap")
    sig = geo_signature(obj)
    if cache and os.path.exists(cache) and os.path.exists(cache + ".json"):
        if json.load(open(cache + ".json")) == sig:
            me.uv_layers[0].data.foreach_set("uv", np.load(cache).astype(np.float32))
            return True
    bpy.ops.object.select_all(action='DESELECT')
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    for slots in set_slots:
        bpy.ops.object.mode_set(mode='EDIT')
        bm = bmesh.from_edit_mesh(me)
        for f in bm.faces:
            f.select_set(f.material_index in slots)
        bm.select_flush(True)
        bmesh.update_edit_mesh(me)
        bpy.ops.uv.smart_project(angle_limit=math.radians(66), island_margin=margin, area_weight=0.0, correct_aspect=True, scale_to_bounds=False)
        bpy.ops.object.mode_set(mode='OBJECT')
    if cache:
        uv = np.empty(len(me.loops) * 2, dtype=np.float32)
        me.uv_layers[0].data.foreach_get("uv", uv)
        np.save(cache, uv)
        json.dump(sig, open(cache + ".json", "w"))
    return False


# ------------------------------------------------------------------------------------------------ baking

def tex_paths(outdir, prefix, setname):
    return {k: os.path.join(outdir, f"{prefix}_{setname}_{k}.jpg") for k in ("color", "orm", "normal")}


def have_textures(outdir, prefix, sets):
    return all(os.path.exists(p) for s in sets for p in tex_paths(outdir, prefix, s[0]).values())


def _srgb(x):
    x = np.clip(x, 0, 1)
    return np.where(x <= 0.0031308, x * 12.92, 1.055 * np.power(x, 1 / 2.4) - 0.055)


def bake(obj, sets, size, outdir, prefix, samples=6, log=print):
    """sets: [(setname, [material names]), ...]. Bakes base colour / roughness / AO (emit) and tangent normals."""
    from PIL import Image
    os.makedirs(outdir, exist_ok=True)
    sc = bpy.context.scene
    sc.render.engine = 'CYCLES'
    sc.cycles.device = 'CPU'
    sc.cycles.use_denoising = False
    sc.render.threads_mode = 'FIXED'; sc.render.threads = 2
    sc.render.bake.margin = 8
    try:
        sc.render.bake.margin_type = 'EXTEND'
    except Exception:
        pass
    bpy.ops.object.select_all(action='DESELECT')
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    mods = [(m, m.show_render, m.show_viewport) for m in obj.modifiers]
    for m, _, _ in mods:
        m.show_render = False; m.show_viewport = False
    mat_set = {}
    for si, (sname, names) in enumerate(sets):
        for nme in names:
            mat_set[nme] = si
    mats = [m for m in obj.data.materials]
    state = {}
    for m in mats:
        nt = m.node_tree
        img = nt.nodes.new("ShaderNodeTexImage"); img.name = "BAKE_TARGET"
        em = nt.nodes.new("ShaderNodeEmission")
        state[m.name] = (img, em, nt.nodes["Material Output"], nt.nodes["Principled BSDF"])
        for nd in nt.nodes:
            nd.select = False
        img.select = True; nt.nodes.active = img
    result = {s[0]: {} for s in sets}
    sig = json.dumps([geo_signature(obj), size, samples, sorted(mat_set)])
    part = lambda sname, pas: os.path.join(outdir, f"_part_{prefix}_{sname}_{pas}.npy")
    sigf = os.path.join(outdir, f"_part_{prefix}.json")
    if not (os.path.exists(sigf) and open(sigf).read() == sig):       # stale partial bake
        for sname, _ in sets:
            for pas in ("color", "rough", "ao", "metal", "normal"):
                if os.path.exists(part(sname, pas)):
                    os.remove(part(sname, pas))
        open(sigf, "w").write(sig)
    for pas in ("color", "rough", "ao", "metal", "normal"):
        if all(os.path.exists(part(sname, pas)) for sname, _ in sets):       # resume an interrupted bake
            for sname, _ in sets:
                result[sname][pas] = np.load(part(sname, pas)).astype(np.float32)
            log(f"   resumed pass {pas}")
            continue
        imgs = [bpy.data.images.new(f"bk_{prefix}_{sname}_{pas}", size, size, alpha=False, float_buffer=True, is_data=True) for sname, _ in sets]
        for m in mats:
            img, em, out, bsdf = state[m.name]
            nt = m.node_tree
            img.image = imgs[mat_set[m.name]]
            if pas == "normal":
                nt.links.new(bsdf.outputs[0], out.inputs["Surface"])
            elif pas == "metal":
                for l in list(em.inputs["Color"].links):
                    nt.links.remove(l)
                mv = float(m.get("bk_metal", 0.0))
                em.inputs["Color"].default_value = (mv, mv, mv, 1)
                nt.links.new(em.outputs[0], out.inputs["Surface"])
            else:
                src = nt.nodes[{"color": "BAKE_COLOR", "rough": "BAKE_ROUGH", "ao": "BAKE_AO"}[pas]].outputs[0]
                nt.links.new(src, em.inputs["Color"])
                nt.links.new(em.outputs[0], out.inputs["Surface"])
        sc.cycles.samples = {"color": samples, "ao": samples * 2, "rough": 2, "metal": 1, "normal": 3}[pas]
        if pas == "normal":
            bpy.ops.object.bake(type='NORMAL', normal_space='TANGENT', margin=8, use_clear=True)
        else:
            bpy.ops.object.bake(type='EMIT', margin=8, use_clear=True)
        for (sname, _), im in zip(sets, imgs):
            a = np.empty(size * size * 4, dtype=np.float32)
            im.pixels.foreach_get(a)
            result[sname][pas] = a.reshape(size, size, 4)[::-1, :, :3].copy()
            bpy.data.images.remove(im)
            np.save(part(sname, pas), result[sname][pas].astype(np.float16))
        log(f"   baked pass {pas}")
    for m in mats:
        img, em, out, bsdf = state[m.name]
        nt = m.node_tree
        nt.links.new(bsdf.outputs[0], out.inputs["Surface"])
        nt.nodes.remove(img); nt.nodes.remove(em)
    for m, a, b in mods:
        m.show_render = a; m.show_viewport = b
    for sname, names in sets:
        r = result[sname]
        p = tex_paths(outdir, prefix, sname)
        Image.fromarray((_srgb(r["color"]) * 255 + 0.5).astype(np.uint8)).save(p["color"], quality=92, subsampling=0)
        orm = np.stack([r["ao"][:, :, 0], r["rough"][:, :, 0], r["metal"][:, :, 0]], axis=2)
        Image.fromarray((np.clip(orm, 0, 1) * 255 + 0.5).astype(np.uint8)).save(p["orm"], quality=92, subsampling=0)
        Image.fromarray((np.clip(r["normal"], 0, 1) * 255 + 0.5).astype(np.uint8)).save(p["normal"], quality=95, subsampling=0)
        for pas in r:
            os.remove(part(sname, pas))
    os.remove(sigf)
    return result


def _gltf_output_group():
    ng = bpy.data.node_groups.get("glTF Material Output")
    if ng is None:
        ng = bpy.data.node_groups.new("glTF Material Output", "ShaderNodeTree")
        ng.interface.new_socket("Occlusion", in_out='INPUT', socket_type='NodeSocketFloat')
        ng.nodes.new("NodeGroupInput")
    return ng


def textured_material(name, paths):
    m = bpy.data.materials.get(name)
    if m is not None:
        bpy.data.materials.remove(m)
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    m.use_backface_culling = True
    nt = m.node_tree
    bsdf = nt.nodes["Principled BSDF"]

    def tex(path, data):
        nd = nt.nodes.new("ShaderNodeTexImage")
        im = bpy.data.images.load(path, check_existing=False)
        if data:
            im.colorspace_settings.name = "Non-Color"
        im.pack()
        nd.image = im
        return nd
    c = tex(paths["color"], False); o = tex(paths["orm"], True); n = tex(paths["normal"], True)
    nt.links.new(c.outputs["Color"], bsdf.inputs["Base Color"])
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(o.outputs["Color"], sep.inputs[0])
    nt.links.new(sep.outputs[1], bsdf.inputs["Roughness"])
    nt.links.new(sep.outputs[2], bsdf.inputs["Metallic"])
    nm = nt.nodes.new("ShaderNodeNormalMap")
    nt.links.new(n.outputs["Color"], nm.inputs["Color"])
    nt.links.new(nm.outputs[0], bsdf.inputs["Normal"])
    grp = nt.nodes.new("ShaderNodeGroup"); grp.node_tree = _gltf_output_group()
    nt.links.new(sep.outputs[0], grp.inputs["Occlusion"])
    return m


def apply_baked(obj, sets, outdir, prefix, mat_prefix):
    """Replace the procedural slots with one textured material per set."""
    me = obj.data
    old = [m.name for m in me.materials]
    remap = {}
    for si, (sname, names) in enumerate(sets):
        for nme in names:
            remap[old.index(nme)] = si
    idx = np.empty(len(me.polygons), dtype=np.int32)
    me.polygons.foreach_get("material_index", idx)
    new = np.array([remap[i] for i in range(len(old))], dtype=np.int32)[idx]
    olds = list(me.materials)
    me.materials.clear()
    for sname, _ in sets:
        me.materials.append(textured_material(f"{mat_prefix}_{sname}", tex_paths(outdir, prefix, sname)))
    me.polygons.foreach_set("material_index", new)
    for m in olds:
        if m.users == 0:
            bpy.data.materials.remove(m)
    me.update()


def finish_mesh(obj, sharp_deg=63):
    """Triangulate (stable tangents for the normal maps), smooth shade, mark sharp edges."""
    me = obj.data
    bm = bmesh.new(); bm.from_mesh(me)
    bmesh.ops.triangulate(bm, faces=bm.faces[:])
    bm.to_mesh(me); bm.free()
    me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    me.set_sharp_from_angle(angle=math.radians(sharp_deg))
    me.update()


def build_object(name, parts, mats):
    """parts: [(Part, material name)], mats: [(name, kind, colour, rough)] -> mesh object with procedural materials."""
    v = []; f = []; fm = []
    names = [m[0] for m in mats]
    for part, mat in parts:
        off = len(v)
        v.extend(tuple(p) for p in part.v)
        f.extend(tuple(i + off for i in fc) for fc in part.f)
        fm.extend([names.index(mat)] * len(part.f))
    me = bpy.data.meshes.new(name)
    me.from_pydata(v, [], f)
    me.validate(verbose=False)
    for nme, kind, col, rough in mats:
        me.materials.append(proc_material(nme, kind, col, rough))
    me.polygons.foreach_set("material_index", fm)
    obj = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(obj)
    finish_mesh(obj)
    return obj
