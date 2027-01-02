#!/usr/bin/env python3
"""Builds the skyscraper level from the table tools/rooftop_layout.py:
  scenes/rooftops.tscn, assets/materials/tower/*.tres, import settings of assets/models/towers/*.glb, docs/MAP.md

    python3 blender/tower_tex.py      # surfaces (only when they change)
    python3 blender/tower_art.py      # graffiti, posters, stains
    python3 blender/tower_arch.py     # models of the towers
    python3 blender/tower_city.py     # the city around them
    python3 tools/build_rooftops.py   # scene; --check = only the layout checks
then let Godot import (godot --headless --import).
"""
import hashlib, json, math, os, random, re, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rooftop_layout as L
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EPS = 1e-4
f = lambda v: ("%.5f" % v).rstrip("0").rstrip(".") if abs(v) > 1e-6 else "0"
exists = lambda res: os.path.exists(os.path.join(ROOT, res.replace("res://", "")))
props_file = os.path.join(ROOT, "assets/models/roof/props.json"); PROPINFO = {p["name"]: p for p in json.load(open(props_file))["props"]} if os.path.exists(props_file) else {}
PROPINFO.update(getattr(L, "OWN_PROPS", {}))
def model_path(m): return f"res://assets/models/towers/{m}.glb" if m.startswith("tw_") else f"res://assets/models/roof/{m}.glb"


# ------------------------------------------------------------------------------------------------ collision volumes
def boxes():
    """(tower, name, x0, x1, y0, y1, z0, z1) of everything solid that is made here."""
    out = []
    for n, t in L.TOWERS.items():
        x0, x1, z0, z1 = t["rect"]; y = t["y"]; out.append((n, "Body", x0, x1, -34.0, y, z0, z1))
        for i, (_, side, a, b, kind, r, h) in enumerate(L.parapets(n)): out.append((n, f"Parapet_{side}{i}", r[0], r[1], y, y + h, r[2], r[3]))
    for name, n, r, (h0, h1), st in L.SOLIDS: y = L.TOWERS[n]["y"]; out.append((n, name, r[0], r[1], y + h0, y + h1, r[2], r[3]))
    B = L.BRIDGE; (bx0, bx1), (bz0, bz1), yt = B["x"], B["z"], B["y"]; yb = yt - B["depth"]; yc = yt - B["roof"]; (hx0, hx1, hz0, hz1), (gx0, gx1) = B["hatch"], B["gap"]
    out += [("X", "Bridge_" + n, *v) for n, v in dict(Floor=(bx0, bx1, yb, yb + B["floor"], bz0, bz1), RoofE=(hx1, bx1, yc, yt, bz0, bz1), RoofW=(bx0, hx0, yc, yt, bz0, bz1), RoofN=(hx0, hx1, yc, yt, bz0, hz0), RoofS=(hx0, hx1, yc, yt, hz1, bz1), WallN=(bx0, bx1, yb + B["floor"], yc, bz0, bz0 + .1), WallS=(bx0, gx0, yb + B["floor"], yc, bz1 - .1, bz1)).items()]; S = L.STAIR; out.append(("X", "StairLanding", *S["x"], S["y1"] - .16, S["y1"], S["landing"], S["z1"]))
    for name, (a, b, c, d, e, g), st in L.BEAMS:
        out.append(("X", name, a, b, c, d, e, g))
        if st == "gondola": out += [("X", name + "_RailN", a, b, d, d + 1.0, e - .03, e + .03), ("X", name + "_RailS", a, b, d, d + 1.0, g - .03, g + .03)]
    H = L.HOOP; yH = L.TOWERS[H["tower"]]["y"]; out.append(("X", "HoopBoard", H["x"] - .9, H["x"] + .9, yH + 2.9, yH + 3.95, H["wall"] - .62, H["wall"] - .59))
    yD = L.TOWERS["D"]["y"]; out.append(("X", "Crane", 36.5, 39.5, yD, yD + 1.9, 15.6, 17.6))
    return out


def hulls():
    """(tower, name, points) convex pieces: ramps, helipad, stair, crane jib, mast legs."""
    out = []
    for name, n, (x0, x1, z0, z1), h, to, st in L.RAMPS:
        y = L.TOWERS[n]["y"]; top = {"N": [(x0, y + h, z0), (x1, y + h, z0)], "S": [(x0, y + h, z1), (x1, y + h, z1)], "W": [(x0, y + h, z0), (x0, y + h, z1)], "E": [(x1, y + h, z0), (x1, y + h, z1)]}[to]; out.append((n, name, [(x, y, z) for x in (x0, x1) for z in (z0, z1)] + top))
    H = L.HELIPAD; y = L.TOWERS[H["tower"]]["y"]; c = H["c"]; r = H["r"] / math.cos(math.pi / 8); out.append((H["tower"], "Helipad", [(c[0] + r * math.cos(math.pi / 8 + k * math.pi / 4), yy, c[1] + r * math.sin(math.pi / 8 + k * math.pi / 4)) for k in range(8) for yy in (y, y + H["h"])]))
    S = L.STAIR; (a, b), z0, z1, y0, y1 = S["x"], S["z0"], S["z1"], S["y0"], S["y1"]; out.append(("X", "Stair", [(x, yy, zz) for x in (a, b) for yy, zz in ((y0, z0), (y1, z1), (y0, z0 - .5), (y1 - .30, z1))]))
    out.append(("X", "StairRail", [(x, yy, zz) for x in (b - .05, b) for yy, zz in ((y0, z0), (y0 + 1, z0), (y1, z1), (y1 + 1, z1))])); out.append(("X", "LandingRail", [(x, yy, zz) for x in (a, b) for yy in (y1, y1 + 1) for zz in (S["landing"], S["landing"] + .05)]))
    def beam(n, name, p, q, w):
        p, q = np.array(p, float), np.array(q, float); z = (q - p) / np.linalg.norm(q - p); u = np.array((0, 1., 0)) if abs(z[1]) < .9 else np.array((1., 0, 0)); x = np.cross(u, z); x /= np.linalg.norm(x); yv = np.cross(z, x); out.append((n, name, [tuple(e + x * i * w / 2 + yv * j * w / 2) for e in (p, q) for i in (-1, 1) for j in (-1, 1)]))
    beam("X", "CraneJib", *L.JIB, .32); bx, bz = -35.0, -33.0
    for k in range(3): an = k * 2.094 + .5; beam("G", f"MastLeg{k}", (bx + 1.5 * math.cos(an), 11, bz + 1.5 * math.sin(an)), (bx + .4 * math.cos(an), 35, bz + .4 * math.sin(an)), .18)
    return out


def prop_box(p):
    """world AABB of a prop from props.json (turned by multiples of 90 degrees, otherwise a square around it)"""
    node, model, t, x, z, yaw, dy = p; s = PROPINFO.get(model, {}).get("size_m", dict(x=1, y=1, z=1)); w, d = s["x"], s["z"]; cz = PROPINFO.get(model, {}).get("cz", 0); x += cz * math.sin(math.radians(yaw)); z += cz * math.cos(math.radians(yaw))
    if yaw % 180 == 90: w, d = d, w
    elif yaw % 180: w = d = max(w, d)
    y = L.TOWERS[t]["y"] + dy; return (t, node, x - w / 2, x + w / 2, y, y + s["y"], z - d / 2, z + d / 2)


# ------------------------------------------------------------------------------------------------ checks
ON_WALL = ("roof_door", "ac_condenser", "string_lights_4", "chair_folded", *getattr(L, "HANGING", ())); FLAT_STYLES = ("plinth", "deck", "grate")


def check():
    err, touch = [], 0; B = boxes(); own = [b for b in B if b[1] != "Body" and b[0] != "X"]; P = [prop_box(p) for p in L.PROPS if p[1] not in L.FLAT]; models = {p[0]: p[1] for p in L.PROPS}
    inter = lambda a, b: min(min(a[3], b[3]) - max(a[2], b[2]), min(a[5], b[5]) - max(a[4], b[4]), min(a[7], b[7]) - max(a[6], b[6]))
    bodies = [b for b in B if b[1] == "Body"]
    for i, a in enumerate(bodies):
        for b in bodies[i + 1:]:
            if inter(a, b) > EPS: err.append(f"towers overlap: {a[0]} {b[0]}")
    ramps = [(n, name, *[v for k in range(3) for v in (min(p[k] for p in pts), max(p[k] for p in pts))]) for n, name, pts in hulls() if not name.startswith(("Crane", "Mast", "Stair", "Landing"))]
    allb = [*own, *ramps, *[b for b in B if b[0] == "X"], *P]
    for i, a in enumerate(allb):
        for b in allb[i + 1:]:
            d = inter(a, b)
            if d > .02:
                if models.get(a[1]) in ON_WALL or models.get(b[1]) in ON_WALL: continue
                err.append(f"overlap {a[0]}/{a[1]} - {b[0]}/{b[1]}: {d:.2f} m")
            elif d > -EPS: touch += 1
    for b in [*own, *P]:
        r = L.TOWERS[b[0]]["rect"]
        if models.get(b[1]) in ON_WALL or b[4] < L.TOWERS[b[0]]["y"] - .5: continue
        if b[2] < r[0] - .25 or b[3] > r[1] + .25 or b[6] < r[2] - .25 or b[7] > r[3] + .25: err.append(f"{b[0]}/{b[1]} sticks out over the roof edge")
    for p, b in zip([p for p in L.PROPS if p[1] not in L.FLAT], P):                                                              # standing on something
        if p[1] in ON_WALL: continue
        if p[6] > 0 and not any(abs(o[5] - b[4]) < .012 and o[2] - .3 < p[3] < o[3] + .3 and o[6] - .3 < p[4] < o[7] + .3 for o in [*own, *P]): err.append(f"{p[0]} floats at {b[4]}")
    flat = {s[0] for s in L.SOLIDS if s[4] in FLAT_STYLES}
    for c in L.CLEAR:
        for b in [*own, *P]:
            if b[0] == c[0] and b[1] not in flat and min(b[3], c[2]) - max(b[2], c[1]) > .02 and min(b[7], c[4]) - max(b[6], c[3]) > .02 and b[4] < L.TOWERS[c[0]]["y"] + 2: err.append(f"{b[0]}/{b[1]} stands in the running line {c}")
    for n, t, x, z, yaw in L.DUMMIES:
        y = L.TOWERS[t]["y"]
        for b in [*own, *P]:
            if b[0] == t and b[5] > y + .2 and math.hypot(max(b[2] - x, 0, x - b[3]), max(b[6] - z, 0, z - b[7])) < 1.3: err.append(f"{n} is too close to {b[1]}")
    for n, t in L.TOWERS.items():                                                             # the roof edge has no undefined parts
        x0, x1, z0, z1 = t["rect"]
        for s in "NESW":
            a = x0 if s in "NS" else z0
            for p, q, k in t[s]:
                if abs(p - a) > EPS: err.append(f"{n} side {s}: gap in the edge list at {a}")
                a = q
            if abs(a - (x1 if s in "NS" else z1)) > EPS: err.append(f"{n} side {s} ends at {a}")
    print(f"layout check: {len(own)} solids, {len(P)} props, {touch} contacts, {len(err)} errors"); [print("  ERROR", e) for e in err]; return err


# ------------------------------------------------------------------------------------------------ materials
W = "res://assets/textures/world/"
STEEL = ("tw_sheet", 1, 1)
# name: texture set, tile metres (u, v), tint, extras
MATS = {"tw_gravel": ("tw_gravel", 1.6, 1.6), "tw_bitumen": ("tw_bitumen", 2, 2), "tw_concrete": ("tw_panel", 2.5, 2.5), "tw_panel": ("tw_panel", 2.5, 2.5), "tw_paver": ("tw_paver", 2, 2, (.60, .575, .535)), "tw_deck": ("tw_deck", 1.8, 1.8), "tw_render": ("tw_render", 1.6, 1.6, (.80, .78, .75)),
        "tw_louver": ("tw_louver", 1, 1), "tw_cassette": ("tw_cassette", 3, 3), "tw_sheet": STEEL, "tw_steel": (*STEEL, (.92, .93, .95)), "tw_darksteel": (*STEEL, (.16, .17, .185)), "tw_yellow": (*STEEL, (1.0, .62, .05), dict(metallic=0)), "tw_white": (*STEEL, (1.25, 1.25, 1.22), dict(metallic=0)),
        "tw_red": (*STEEL, (.9, .08, .05), dict(emission=(1, .08, .04, 1.5))), "tw_green": (*STEEL, (.1, .8, .35), dict(emission=(.1, 1, .4, 1.0))), "tw_helipad": ("tw_bitumen", 2, 2, (.95, 1.35, 1.25)), "tw_checker": ("tw_grating", .3, .3, (.85, .86, .9)), "tw_grating": ("tw_grating", .3, .3, (1, 1, 1), dict(scissor=1)),
        "tw_grating_solid": ("tw_grating", .3, .3, (1, 1, 1), dict(scissor=1)), "tw_curtain": ("tw_curtain", 1, 1)}
# the city far below and around: tint, shade and shadows are in the vertex colours
VC = dict(vcol=1)
MATS.update({"tw_city_glass": ("tw_curtain", 1, 1, (.95, .95, .95), VC), "tw_city_metal": ("tw_cassette", 1, 1, (.95, .95, .95), VC), **{f"tw_city_{n}": (f"tw_city_{n}", 1, 1, (.95, .95, .95), VC) for n in ("grid", "band", "flat", "brick")}, "tw_city_roof": ("tw_bitumen", 1, 1, (2.2, 2.2, 2.15), VC), "tw_city_road": ("tw_bitumen", 1, 1, (1.9, 1.85, 1.8), VC), "tw_city_green": ("tw_gravel", 1, 1, (.34, .52, .17), VC), "tw_city_plain": ("tw_render", 1, 1, (1.15, 1.15, 1.15), dict(metallic=0, **VC)), "tw_city_line": (*STEEL, (1.3, 1.3, 1.25), dict(metallic=0, vcol=1)), "tw_city_car": (*STEEL, (1.25, 1.25, 1.25), dict(metallic=0.2, roughness=.28, vcol=1))})
MATS.update(getattr(L, "MORE_MATS", {}))
# these carry dirt and wear in the corner colours of the towers (blender/tower_wear.py); models without colours are not changed by it
for _n in ("tw_gravel", "tw_bitumen", "tw_concrete", "tw_panel", "tw_paver", "tw_deck", "tw_render", "tw_cassette", "tw_louver"): _v = list(MATS[_n]); MATS[_n] = (*_v[:3], _v[3] if len(_v) > 3 else (1, 1, 1), {**(_v[4] if len(_v) > 4 else {}), **VC})


def texfile(st, k): b = f"{'' if st.startswith('res:') else W}{st}_{k}"; return b + (".jpg" if exists(b + ".jpg") else ".png")


def materials():
    d = os.path.join(ROOT, "assets/materials/tower"); os.makedirs(d, exist_ok=True)
    for name, v in MATS.items():
        st, u, w = v[:3]; c = v[3] if len(v) > 3 else (1, 1, 1); x = v[4] if len(v) > 4 else {}; o = ["[gd_resource type=\"ORMMaterial3D\" format=3]", ""]
        for i, k in enumerate(("color", "normal", "orm")): o.append(f'[ext_resource type="Texture2D" path="{texfile(st, k)}" id="{i}"]')
        o += ["", "[resource]", f'resource_name = "{name}"', f"albedo_color = Color({f(c[0])}, {f(c[1])}, {f(c[2])}, 1)", 'albedo_texture = ExtResource("0")', "normal_enabled = true", 'normal_texture = ExtResource("1")', 'orm_texture = ExtResource("2")', f"uv1_scale = Vector3({f(1 / u)}, {f(1 / w)}, 1)", "texture_filter = 5"]
        if "metallic" in x and "roughness" not in x: o[0] = o[0].replace("ORMMaterial3D", "StandardMaterial3D"); o = [q for q in o if not q.startswith("orm_texture")] + [f"metallic = {x['metallic']}", 'roughness_texture = ExtResource("2")', "roughness_texture_channel = 1", "roughness = 1.0", "ao_enabled = true", 'ao_texture = ExtResource("2")', "ao_texture_channel = 0"]
        elif "roughness" in x: o[0] = o[0].replace("ORMMaterial3D", "StandardMaterial3D"); o = [q for q in o if not q.startswith("orm_texture")] + [f"metallic = {x['metallic']}", f"roughness = {x['roughness']}"]
        if "relief" in x: o += [f"normal_scale = {x['relief']}"]
        if x.get("vcol"): o += ["vertex_color_use_as_albedo = true"]
        if x.get("scissor"): o += ["transparency = 2", "alpha_scissor_threshold = 0.45", "cull_mode = 2", "alpha_antialiasing_mode = 1"]
        if "emission" in x: e = x["emission"]; o += ["emission_enabled = true", f"emission = Color({e[0]}, {e[1]}, {e[2]}, 1)", f"emission_energy_multiplier = {e[3]}"]
        open(f"{d}/{name}.tres", "w").write("\n".join(o) + "\n")
    glass = lambda n, c, a, extra: open(f"{d}/{n}.tres", "w").write("\n".join(['[gd_resource type="StandardMaterial3D" format=3]', "", "[resource]", f'resource_name = "{n}"', f"albedo_color = Color({c}, {a})", "roughness = 0.04", "metallic_specular = 0.7", *extra]) + "\n")
    glass("tw_glass", "0.62, 0.74, 0.74", .16, ["transparency = 1", "cull_mode = 2"]); glass("tw_roofglass", "0.085, 0.13, 0.15", 1, ["metallic = 0.35"])


def imports():
    """The glbs hold only material names; the import settings point them to the shared .tres files."""
    d = os.path.join(ROOT, "assets/models/towers"); tpl = open(os.path.join(ROOT, "assets/models/block_2.glb.import")).read(); names = sorted([*MATS, "tw_glass", "tw_roofglass"])
    sub = '_subresources={\n"materials": {\n' + ",\n".join(f'"{n}": {{\n"use_external/enabled": true,\n"use_external/path": "res://assets/materials/tower/{n}.tres"\n}}' for n in names) + "\n}\n}"
    for g in sorted(os.listdir(d)):
        if not g.endswith(".glb"): continue
        p = f"{d}/{g}.import"; s = open(p).read() if os.path.exists(p) else re.sub(r'uid="[^"]*"\n', "", re.sub(r"block_2\.glb-[0-9a-f]+\.scn", g + "-00000000000000000000000000000000.scn", tpl)).replace("models/block_2.glb", "models/towers/" + g)
        s = re.sub(re.escape(g) + r"-0{32}\.scn", f"{g}-{hashlib.md5(('res://assets/models/towers/' + g).encode()).hexdigest()}.scn", s)
        s = s[:s.index("_subresources=")] + sub + "\n" + s[s.index("gltf/naming_version"):]; open(p, "w").write(s)


# ------------------------------------------------------------------------------------------------ scene
def xf(x, y, z, yaw=0.0): c, s = math.cos(math.radians(yaw)), math.sin(math.radians(yaw)); return "Transform3D(" + ", ".join(f(v) for v in (c, 0, s, 0, 1, 0, -s, 0, c, x, y, z)) + ")"
def basis(x, y, z, o): return "Transform3D(" + ", ".join(f(v) for v in (x[0], y[0], z[0], x[1], y[1], z[1], x[2], y[2], z[2], *o)) + ")"
def look(d): d = np.array(d, float); z = d / np.linalg.norm(d); x = np.cross((0, 1, 0), z); x /= np.linalg.norm(x); return basis(x, np.cross(z, x), z, (0, 60, 0))


def scene():
    ext, sub, nodes = {}, [], []; E = lambda path, ty: (ext.setdefault(path, (ty, f"e{len(ext)}")), f'ExtResource("{ext[path][1]}")')[1]
    def S(ty, *lines): i = f"s{len(sub)}"; sub.append("\n".join([f'[sub_resource type="{ty}" id="{i}"]', *lines])); return f'SubResource("{i}")'
    def N(name, ty, parent, *lines, inst=None): nodes.append("\n".join([f'[node name="{name}"' + (f' type="{ty}"' if ty else "") + (f' parent="{parent}"' if parent is not None else "") + (f" instance={inst}" if inst else "") + "]", *lines]))
    packed = lambda p: E(p, "PackedScene"); script = lambda p: E(p, "Script")
    sky = json.load(open(os.path.join(ROOT, "assets/sky/sky.json"))) if exists("res://assets/sky/sky.json") else None
    N("Rooftops", "Node3D", None, f'script = {script("res://scripts/world/rooftops.gd")}')
    # ---- light: the sky photo is turned so that the sun stands behind the left shoulder of the spawn
    want = (-.55, .42); env = ["background_mode = 2", "ambient_light_source = 3", "ambient_light_sky_contribution = 1.0", "ambient_light_energy = 0.8", "reflected_light_source = 2", "tonemap_mode = 4", "tonemap_exposure = 0.84", "adjustment_enabled = true", "adjustment_contrast = 1.07", "adjustment_saturation = 1.08", "ssao_enabled = true", "ssao_radius = 1.4", "ssao_intensity = 1.6", "ssao_power = 1.5", "glow_enabled = true", "glow_intensity = 0.35", "glow_strength = 0.9", "glow_bloom = 0.0", "glow_hdr_threshold = 1.3",
           "fog_enabled = true", "fog_light_color = Color(0.70, 0.77, 0.88, 1)", "fog_light_energy = 0.62", "fog_sun_scatter = 0.08", "fog_density = 0.0009", "fog_aerial_perspective = 0.4", "fog_sky_affect = 0.0", "fog_height = -70.0", "fog_height_density = 0.0028"]
    if sky and exists("res://assets/sky/rooftop_sky.tres"):
        s0 = np.array(sky["sun"]["direction_to_sun"]); turn = math.atan2(*want) - math.atan2(s0[0], s0[2]); c, s = math.cos(turn), math.sin(turn); to_sun = (c * s0[0] + s * s0[2], s0[1], -s * s0[0] + c * s0[2])
        env += [f'sky = {E("res://assets/sky/rooftop_sky.tres", "Sky")}', f"sky_rotation = Vector3(0, {f(turn)}, 0)"]; energy = 2.7; col = (1, .965, .90)
    else: to_sun = (-.55, .74, .42); m = S("ShaderMaterial", f'shader = {E("res://assets/sky.gdshader", "Shader")}'); env += [f"sky = {S('Sky', 'sky_material = ' + m)}"]; energy, col = 1.4, (1, .94, .85)
    N("WorldEnvironment", "WorldEnvironment", ".", f"environment = {S('Environment', *env)}")
    N("Sun", "DirectionalLight3D", ".", f"transform = {look(to_sun)}", f"light_color = Color({col[0]}, {col[1]}, {col[2]}, 1)", f"light_energy = {energy}", "light_angular_distance = 0.5", "shadow_enabled = true", "shadow_blur = 1.2", "directional_shadow_mode = 2", "directional_shadow_blend_splits = true", "directional_shadow_max_distance = 130.0", "directional_shadow_split_1 = 0.07", "directional_shadow_split_2 = 0.2", "directional_shadow_split_3 = 0.45")
    N("SpawnPoint", "Marker3D", ".", f"transform = {xf(*L.SPAWN)}"); N("Combo", "CanvasLayer", ".", f'script = {script("res://scripts/ui/combo.gd")}')
    # ---- models
    N("Towers", "Node3D", ".")
    for n in [*L.TOWERS, "extras"]: N("Tower_" + n, None, "Towers", inst=packed(f"res://assets/models/towers/tw_{n}.glb"))
    N("Backdrop", "Node3D", "."); mid = ((L.PODIUM[0] + L.PODIUM[1]) / 2, (L.PODIUM[2] + L.PODIUM[3]) / 2); N("City", None, "Backdrop", inst=packed("res://assets/models/towers/tw_city.glb"))
    # ---- collision
    N("Collision", "Node3D", "."); bodies = {}
    for t, n, x0, x1, y0, y1, z0, z1 in boxes(): bodies.setdefault(t, []).append((n, S("BoxShape3D", f"size = Vector3({f(x1 - x0)}, {f(y1 - y0)}, {f(z1 - z0)})"), xf((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2)))
    for t, n, pts in hulls(): c = np.mean(pts, 0); bodies.setdefault(t, []).append((n, S("ConvexPolygonShape3D", "points = PackedVector3Array(" + ", ".join(f(v) for p in pts for v in np.array(p) - c) + ")"), xf(*c)))
    for t, sh in bodies.items():
        N("Body_" + t, "StaticBody3D", "Collision")
        for n, s, x in sh: N(n, "CollisionShape3D", f"Collision/Body_{t}", f"transform = {x}", f"shape = {s}")
    N("Occluders", "Node3D", ".")
    for n, t in L.TOWERS.items(): x0, x1, z0, z1 = t["rect"]; h = t["y"] + 140; occ = S("BoxOccluder3D", f"size = Vector3({f(x1 - x0 - 1.4)}, {f(h)}, {f(z1 - z0 - 1.4)})"); N("Occluder_" + n, "OccluderInstance3D", "Occluders", f"transform = {xf((x0 + x1) / 2, t['y'] - .4 - h / 2, (z0 + z1) / 2)}", f"occluder = {occ}")
    # ---- props
    N("Props", "Node3D", "."); todo = set()
    for p in L.PROPS:
        node, model, t, x, z, yaw, dy = p; y = L.TOWERS[t]["y"] + dy; res = model_path(model)
        if exists(res): N(node, None, "Props", f"transform = {xf(x, y, z, yaw)}", inst=packed(res)); continue
        todo.add(model)                                                                       # stand-in of the same size until the model is there
        if model in ON_WALL: continue
        s = PROPINFO.get(model, {}).get("size_m", dict(x=1, y=1, z=1)); cl = PROPINFO.get(model, {}).get("clearance", 0); N(node, "StaticBody3D", "Props", f"transform = {xf(x, y + cl, z, yaw)}"); sz = f"size = Vector3({s['x']}, {s['y'] - cl}, {s['z']})"; up = f"transform = {xf(0, (s['y'] - cl) / 2, 0)}"; N("Mesh", "MeshInstance3D", "Props/" + node, up, f"mesh = {S('BoxMesh', sz)}"); N("Shape", "CollisionShape3D", "Props/" + node, up, f"shape = {S('BoxShape3D', sz)}")
    N("SwingBars", "Node3D", "."); bar = "res://assets/models/roof/scaffold_bar.glb" if exists("res://assets/models/roof/scaffold_bar.glb") else "res://assets/models/swing_bar.glb"
    for n, t, x, z in L.BARS: N(n, "Node3D", "SwingBars", f"transform = {xf(x, L.TOWERS[t]['y'], z)}", f'script = {script("res://scripts/world/swing_bar.gd")}'); N("Model", None, "SwingBars/" + n, inst=packed(bar))
    N("Dummies", "Node3D", ".")
    for n, t, x, z, yaw in L.DUMMIES: N(n, None, "Dummies", f"transform = {xf(x, L.TOWERS[t]['y'], z, yaw)}", inst=packed("res://scenes/dummy.tscn"))
    N("Lights", "Node3D", ".")
    for n, t, (x, h, z), c, e, rng in getattr(L, "LIGHTS", []): N(n, "OmniLight3D", "Lights", f"transform = {xf(x, L.TOWERS[t]['y'] + h, z)}", f"light_color = Color({c[0]}, {c[1]}, {c[2]}, 1)", f"light_energy = {e}", f"omni_range = {rng}", "distance_fade_enabled = true", "distance_fade_begin = 30.0", "distance_fade_length = 10.0")
    # ---- paint, paper and wear: thin sheets with the relief of the wall below (assets/shaders/wall_paint.gdshader)
    N("Paint", "Node3D", "."); tex = lambda n: E(n, "Texture2D"); G_, D_ = "res://assets/textures/graffiti/", "res://assets/textures/decals/"; mats, quads = {}, {}
    WALL = {"panel": ("tw_panel", 2.5, 1.0, 0.0), "louver": ("tw_louver", 1.0, .9, 1.0), "cassette": ("tw_cassette", 3.0, .8, .8), "paver": ("tw_paver", 2.0, 1.0, .9), "bitumen": ("tw_bitumen", 2.0, 1.0, 0.0), "gravel": ("tw_gravel", 1.6, 1.0, .5), "deck": ("tw_deck", 1.8, 1.0, .5), "sheet": ("tw_sheet", 1.0, .6, 0.0), "render": ("tw_render", 1.6, 1.0, 0.0), "none": ("tw_sheet", 1.0, .2, 0.0)}; order = [0]
    def sheet(name, img, cell, pos, side, w, h, roll, wall, gloss=.62, near=0.0, lift=.006):
        ws, tile, relief, gaps = WALL[wall]; key = (img, cell, wall, gloss)
        if key not in mats: q = (0, 0, 1, 1) if cell is None else ((cell[2] % cell[0]) / cell[0], (cell[2] // cell[0]) / cell[1], 1 / cell[0], 1 / cell[1]); mats[key] = S("ShaderMaterial", f'shader = {E("res://assets/shaders/wall_paint.gdshader", "Shader")}', f"shader_parameter/art = {tex(img)}", f"shader_parameter/wall_normal = {tex(W + ws + '_normal.png')}", f"shader_parameter/wall_orm = {tex(W + ws + '_orm.png')}", f"shader_parameter/region = Vector4({', '.join(f(v) for v in q)})", f"shader_parameter/wall_scale = Vector2({f(1 / tile)}, {f(1 / tile)})", f"shader_parameter/relief = {relief}", f"shader_parameter/gaps = {gaps}", f"shader_parameter/gloss = {gloss}")
        qk = (round(w, 3), round(h, 3)); quads.setdefault(qk, None); quads[qk] = quads[qk] or S("QuadMesh", f"size = Vector2({f(w)}, {f(h)})"); n = np.array({"S": (0, 0, 1), "N": (0, 0, -1), "E": (1, 0, 0), "W": (-1, 0, 0), "U": (0, 1, 0)}[side], float); up = np.array((0, 0, -1.)) if side == "U" else np.array((0, 1., 0)); x = np.cross(up, n); an = math.radians(roll); x, up = x * math.cos(an) + up * math.sin(an), up * math.cos(an) - x * math.sin(an); order[0] += 1
        N(name, "MeshInstance3D", "Paint", f"transform = {basis(x, up, n, np.array(pos, float) + n * (lift + .0004 * (order[0] % 12)))}", "cast_shadow = 0", f"mesh = {quads[qk]}", f"surface_material_override/0 = {mats[key]}", *([f"visibility_range_end = {near}"] if near else []))
    R = random.Random(7); blocked = [b for b in boxes() if b[1] != "Body"] + [prop_box(p) for p in L.PROPS] + [(n, name, *[v for k_ in range(3) for v in (min(p[k_] for p in pts), max(p[k_] for p in pts))]) for n, name, pts in hulls()]; k = 0
    for n, t, r, (h0, h1), st in L.SOLIDS:                                                     # run-off under the copings of concrete walls (below the paint)
        if st != "core": continue
        for x in np.arange(r[0] + .9, r[1] - .5, 2.2): sheet(f"Streak_{k}", D_ + "streak.png", None, (x + R.uniform(-.4, .4), L.TOWERS[t]["y"] + h1 - .78, r[3]), "S", 1.1, 1.4, 0, "panel", .8, 45, .003); k += 1
    for n, img, cell, t, (x, h, z), side, w, hh, roll, wall in L.ART: sheet(n, (D_ if img.startswith("wallart") else G_) + img + ".png", cell, (x, L.TOWERS[t]["y"] + h, z), side, w, hh, roll, wall, .8 if img in ("posters", "stickers") else .34 if "chrome" in img else .58, 0 if w * hh > 3 else 70)
    for i, (t, side, x, h, z, c) in enumerate(L.STICKERS): sheet(f"Sticker_{i}", G_ + "stickers.png", (4, 4, c), (x, L.TOWERS[t]["y"] + h, z), side, .17, .17, R.uniform(-14, 14), "none", .5, 25, .010)
    for t, a in L.TOWERS.items():
        if a["facade"] == "core" and t != "G": continue
        x0, x1, z0, z1 = a["rect"]; cnt = {"puddle": 0, "dirt": 0}
        for _ in range(400):
            kind = "puddle" if cnt["puddle"] < 3 else "dirt"
            if kind == "dirt" and cnt["dirt"] >= 5: break
            rr = R.uniform(.9, 1.9); x, z = R.uniform(x0 + rr + .4, x1 - rr - .4), R.uniform(z0 + rr + .4, z1 - rr - .4)
            if any(b[2] - rr < x < b[3] + rr and b[6] - rr < z < b[7] + rr for b in blocked if b[0] == t): continue
            on = [p for p in a["patches"] if p[0] - rr < x < p[1] + rr and p[2] - rr < z < p[3] + rr]; whole = [p for p in on if p[0] + rr < x < p[1] - rr and p[2] + rr < z < p[3] - rr]
            if on and not whole: continue
            floor = (whole[0][4] if whole else a["base"]).replace("tw_", "")
            if kind == "puddle" and floor == "gravel": continue
            sheet(f"{kind.title()}_{k}", D_ + ("puddle_color.png" if kind == "puddle" else "dirt.png"), None, (x, a["y"], z), "U", 2 * rr, 2 * rr * R.uniform(.7, 1), R.uniform(0, 360), floor if kind == "dirt" else "none", .06 if kind == "puddle" else .85, 60); k += 1; cnt[kind] += 1
    def floor_at(t, x, z): hit = [p[4] for p in L.TOWERS[t]["patches"] if p[0] < x < p[1] and p[2] < z < p[3]]; return (hit[0] if hit else L.TOWERS[t]["base"]).replace("tw_", "")
    def litter(t, c, x, z, size, roll): sheet(f"Litter_{order[0]}", D_ + "litter.png", (4, 2, c), (x, L.TOWERS[t]["y"], z), "U", size, size, roll, floor_at(t, x, z), .75, 55, .004)
    for q in L.LITTER: litter(*q)
    for t, a in L.TOWERS.items():                                                             # the wind leaves the same things everywhere: along the walls
        if t in ("H1", "H2"): continue
        x0, x1, z0, z1 = a["rect"]; n = 0
        for _ in range(300):
            if n >= 7: break
            c = R.choice((0, 0, 1, 3, 3, 6)); sz = R.uniform(1.1, 1.9); x, z = R.uniform(x0 + 1.1, x1 - 1.1), R.uniform(z0 + 1.1, z1 - 1.1); gap = min([math.hypot(max(b[2] - x, 0, x - b[3]), max(b[6] - z, 0, z - b[7])) for b in blocked if b[0] == t] or [9])
            if sz * .5 < gap < sz * .5 + .5: litter(t, c, x, z, sz, R.uniform(0, 360)); n += 1
    art = os.path.join(ROOT, "tools/city_art.json")                                           # house-high pictures in the city around
    for q in json.load(open(art)) if os.path.exists(art) else []: sheet("City_" + q["img"], (D_ if q["img"].startswith("wallart") else G_) + q["img"] + ".png", None, q["pos"], q["side"], q["w"], q["h"], 0, "none", .8, 0, .05)
    for n in [p[0] for p in L.PROPS if p[1] == "tw_pigeons"]: nodes[:] = [q + f'\nscript = {script("res://scripts/world/pigeons.gd")}' if q.startswith(f'[node name="{n}"') else q for q in nodes]
    if hasattr(L, "extra_nodes"): L.extra_nodes(N, S, E, packed, script, xf, tex)
    # ---- falling, player, camera, HUD
    N("KillZone", "Area3D", ".", f"transform = {xf(mid[0], -22, mid[1])}", "collision_layer = 0", "collision_mask = 2", "monitorable = false", f'script = {script("res://scripts/world/fall_reset.gd")}'); N("CollisionShape3D", "CollisionShape3D", "KillZone", f"shape = {S('BoxShape3D', 'size = Vector3(600, 20, 600)')}")
    N("Player", None, ".", f"transform = {xf(*L.SPAWN)}", inst=packed("res://scenes/player.tscn")); N("CameraRig", None, ".", inst=packed("res://scenes/camera_rig.tscn")); N("HUD", None, ".", inst=packed("res://scenes/hud.tscn"))
    head = ["[gd_scene format=3]", ""] + [f'[ext_resource type="{ty}" path="{p}" id="{i}"]' for p, (ty, i) in ext.items()]
    open(os.path.join(ROOT, "scenes/rooftops.tscn"), "w").write("\n".join(head) + "\n\n" + "\n\n".join(sub) + "\n\n" + "\n\n".join(nodes) + "\n"); print(f"scenes/rooftops.tscn: {len(nodes)} nodes" + (f"; stand-ins for {sorted(todo)}" if todo else ""))


# ------------------------------------------------------------------------------------------------ docs/MAP.md
NAMES = {"A": "Start roof: calm, free middle for flips, three dummies, benches", "B": "Plant roof: vault line east, slide line west, main mural", "C": "Glass tower: low steps, 35 degree roof, skylights, catwalk", "D": "Plant terrace: drop house with a row of three dummies, three swing bars, window-cleaning crane", "E": "Wooden terrace with string lights, ramp, skylight domes",
         "F2": "The crew's roof: sofa, fire drum, boombox, skate obstacles, climb walls 2 and 3 m", "F1": "Gravel roof under the 4 m party wall: tic-tac corner, 2 m chimney, water tank", "G": "High tower: 6 m core wall, lattice mast, best view", "J": "Helipad", "H1": "Small high roof beside the wall-run gap", "H2": "Small high roof, other wall of the gap"}
MOVES = [("Gap 3 m, 1 m down", "A > B", "the open edge in front of the start"), ("Vaults 0.5 / 0.75 / 1.0 / 1.2 m, 3.5-5 m apart", "B", "z = -23, heading east"), ("Kong gap (two 1 m ducts, 1.2 m between them)", "B", "x = 10.6 and 12.6"), ("Edge 2.5 m up over a 2.5 m gap", "B > C", "end of the vault line"),
         ("Long top to slide over, 4 m", "B", "skylight, z = -33, heading west"), ("Slide under 1.05 m", "B", "duct on legs, x = 4.5"), ("1.5 m wall from a sprint", "B", "fire wall, x = -1"), ("Service stair, 6 m", "B > G", "west wall"),
         ("Steps 0.1 / 0.2 / 0.35 / 0.5 / 0.7 m", "C", "z = -23, heading east"), ("Sky bridge, 12 m", "C > J", "walk on its roof"), ("35 degree roof, 3.5 m high", "C", "north side"), ("Gap 4.5 m, level", "C > D", "catwalk, onto the drop house"), ("3 m edge above three dummies, 3.2 m apart", "D", "drop house, heading south"),
         ("Three swing bars", "D", "x = 25, heading south"), ("Gap 4 m, 1.5 m up", "D > A", "way back to the start"), ("Gap 2 m, 2 m up", "D > E", ""), ("Wall run, wall on the right / on the left, 8 m gap", "E > F2", "between H1 and H2"), ("Climb walls 2.0 and 3.0 m", "F2, F1", "west side of both roofs"), ("Climb wall 2.5 m", "A", "louvred plant room"),
         ("Gap 5 m, level", "F2 > F1", ""), ("Gap 4 m, 1 m down", "F1 > A", "way back to the start"), ("Sprint up a wall: 3 m (grab), 4 m and 6 m (kick off, wall flip)", "B, F1, G", "mural, party wall, core"), ("Tic-tac corner onto a 3 m platform, from there onto G", "F1", "north-west corner"), ("2 m chimney", "F1", "between the two flues"),
         ("Drop 4 m, roll", "G > F1", ""), ("Balance beam over the abyss, 3.9 m", "E > A", "x = -6"), ("Gap 3.5 m", "E > A", "x = -2"), ("Window cradle as a stepping stone, gaps 4.5 and 4.2 m", "J > D", "z = 11"), ("Ledges to shimmy, with corners", "D, A, F2", "every plant room edge"), ("Flat area for flips", "A", "8 x 20 m")]


def docs():
    W_, D_ = (-46, 82), (-42, 42); g = [["." for _ in range((W_[1] - W_[0]) // 2 + 1)] for _ in range((D_[1] - D_[0]) // 2 + 1)]
    def put(x0, x1, z0, z1, ch):
        for j in range(len(g)):
            for i in range(len(g[0])):
                x, z = W_[0] + 2 * i, D_[0] + 2 * j
                if x0 <= x <= x1 and z0 <= z <= z1: g[j][i] = ch
    for n, t in L.TOWERS.items(): put(*t["rect"], "H" if n[0] == "H" else "f" if n == "F2" else n[0])
    put(*L.BRIDGE["x"], *L.BRIDGE["z"], "="); put(46, 52, 10, 12, "u"); put(-6, -6, 14, 17, "|"); g[(6 - D_[0]) // 2][(0 - W_[0]) // 2] = "S"
    o = ["# The level: skyscraper roofs (`res://scenes/rooftops.tscn`)", "", "Generated by `tools/build_rooftops.py` from the table `tools/rooftop_layout.py` - **change the table, then run** `python3 blender/tower_arch.py`, `python3 tools/build_rooftops.py` and a Godot import. The former test map is described in `TEST_MAP.md`, it is only used by the automatic tests. The level has secrets: `EASTER_EGGS.md` (spoilers).", "",
         f"Eleven connected tower tops {min(t['y'] for t in L.TOWERS.values()) - L.STREET:.0f}-{max(t['y'] for t in L.TOWERS.values()) - L.STREET:.0f} m above the street (crown of the core 171 m, tip of the mast 215 m). y = 0 is the start roof. One character = 2 m, north (-Z, view of the spawn) is up.", "", "```", *["".join(r).rstrip(".") or "." for r in g], "```", "", "`S` start, `=` sky bridge, `u` window cradle, `|` beam, `f` tower F2, `H` H1 (north) and H2 (south).", "", "## Roofs", "", "| roof | height y | x | z | what it is |", "|---|---|---|---|---|"]
    o += [f"| {n} | {t['y']:+.1f} | {t['rect'][0]}..{t['rect'][1]} | {t['rect'][2]}..{t['rect'][3]} | {NAMES[n]} |" for n, t in L.TOWERS.items()]
    o += ["", "## Lines", "", "- **Big round**: start > B > up to C > catwalk to D > A. About 20 s.", "- **Far round**: C > sky bridge > J (helipad) > window cradle > D > bars > E > wall run > F2 > F1 > A.", "- **High round**: B > stair > G > 4 m drop > F1 > A. Or up to G over the tic-tac corner.", "", "## Where to train what", "", "Every line of this table is played by the bot in `tests/rooftop_test.gd` with the real controller.", "", "| move | roof | where |", "|---|---|---|", *[f"| {a} | {b} | {c} |" for a, b, c in MOVES], "",
          "## Good to know", "", "- **Falling**: 22 m below the roofs the picture fades and the player stands where he last stood safely (`scripts/world/fall_reset.gd`). Backspace still goes to the start.", "- **Collision** is made of boxes and convex pieces from the same table, one body per tower, roofs without seams. Props bring their own simple shapes.", "- **Light**: the sun direction is measured in the sky photo; the whole sky is turned so that the sun stands behind the left shoulder at the start.", "- **Paint**: thin sheets with the relief of the wall below (`assets/shaders/wall_paint.gdshader`).", "- **City**: `blender/tower_city.py`, shadows of the distant houses are baked into vertex colours.", "- `tests/rooftop_fuzz.gd` plays at random, `tests/rooftop_shots.gd` takes the pictures.", ""]
    open(os.path.join(ROOT, "docs/MAP.md"), "w").write("\n".join(o)); print("docs/MAP.md written")


if __name__ == "__main__":
    bad = check()
    if "--check" not in sys.argv: materials(); imports(); scene(); docs()
    sys.exit(1 if bad else 0)
