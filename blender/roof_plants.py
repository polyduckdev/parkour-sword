"""Plant atlas: leaf-by-leaf high-poly plants modelled here, rendered orthographically in Cycles (colour+alpha, normal) -> rt_plants."""
import sys; sys.path.insert(0, "/home/claude/game/blender")
from roof_common import *
import cv2
bpy.ops.wm.read_factory_settings(use_empty=True); r = random.Random(11); V, F, C = [], [], []
def leaf(p, d, up, L, W_, col, curl=.25, seg=4, fold=.25):
    """curved leaf starting at p along d"""
    d = np.array(d, float); d /= np.linalg.norm(d); up = np.array(up, float); s = np.cross(d, up); s /= np.linalg.norm(s) + 1e-9; n = np.cross(s, d); b = len(V)
    for i in range(seg + 1):
        t = i / seg; c = np.array(p) + d * L * t - n * curl * L * t * t; w = W_ * math.sin(pi_ * min(1, .12 + .88 * t) ** .8) * .5 if seg > 2 else W_ * .5 * (1 - t)
        for k in (-1, 0, 1): V.append(c + s * k * w + n * (abs(k) * w * fold)); C.append([q * (.82 if k == 0 else 1.0) * (.75 + .30 * t) for q in col])
    for i in range(seg):
        for k in (0, 1): a = b + i * 3 + k; F.append((a, a + 1, a + 4, a + 3))
def stem(P, rad, col):
    for a, c in zip(P[:-1], P[1:]):
        a, c = np.array(a, float), np.array(c, float); d = c - a; s = np.cross(d, (0, 1, 0)); s /= np.linalg.norm(s) + 1e-9; b = len(V); V.extend([a - s * rad, a + s * rad, c + s * rad, c - s * rad]); C.extend([col] * 4); F.append((b, b + 1, b + 2, b + 3))
pi_ = math.pi; J = lambda c, k=.16: [max(0, q * (1 + r.uniform(-k, k))) for q in c]; G = lambda a, b, c: lin(a, b, c)
def cell(i, j): return i * 1.0, -j * 1.0       # x0, z0 (bottom)
def grass(x, z):
    for _ in range(330): a = r.uniform(-1, 1); L = r.uniform(.45, .98) * (1 - .25 * abs(a)); leaf((x + .5 + a * .10, r.uniform(-.1, .1), z + .01), (a * .75 + r.uniform(-.2, .2), r.uniform(-.4, .4), 1.1), (0, 1, .01), L, .011, J(G(*r.choice(((126, 138, 70), (104, 122, 62), (166, 156, 98), (88, 110, 54))))), r.uniform(.05, .42) * (1 if r.random() < .5 else -1), 6, .3)
    for _ in range(16): a = r.uniform(-.5, .5); p = np.array((x + .5 + a * .1, 0, z)); q = p + np.array((a * .55, 0, r.uniform(.75, .93))); stem([p, q], .0018, G(170, 150, 100)); [leaf(q - (q - p) * t, (r.uniform(-.5, .5), r.uniform(-.5, .5), 1), (0, 1, 0), .04, .006, J(G(190, 168, 124)), .1, 2) for t in np.linspace(0, .22, 26)]
def lavender(x, z):
    for _ in range(260): a = r.uniform(-1, 1); leaf((x + .5 + a * .16, r.uniform(-.1, .1), z + r.uniform(0, .25)), (a * .8 + r.uniform(-.3, .3), r.uniform(-.5, .5), 1), (0, 1, .01), r.uniform(.12, .24), .012, J(G(122, 138, 112)), .2, 3)
    for _ in range(46):
        a = r.uniform(-1, 1); p = np.array((x + .5 + a * .15, r.uniform(-.08, .08), z + .1)); q = np.array((x + .5 + a * .44 + r.uniform(-.03, .03), p[1], z + r.uniform(.66, .97) - .22 * a * a)); stem([p, p * .5 + q * .5 + (a * .03, 0, .0), q], .0022, J(G(112, 130, 92)))
        for t in np.linspace(0, .24, 11): c = q - (q - p) * t; [leaf(c, (r.uniform(-1, 1), r.uniform(-1, .4), .7), (0, 1, 0), .026, .018, J(G(*r.choice(((124, 98, 168), (104, 80, 150), (146, 120, 186))))), .2, 3) for _ in range(6)]
def broad(x, z):
    for k in range(95): a = r.uniform(-1, 1); h = r.uniform(0, .5); y = r.uniform(-.2, .2); p = (x + .5 + a * .22, y, z + h); leaf(p, (a * 1.0 + r.uniform(-.4, .4), r.uniform(-.7, .3), r.uniform(.25, 1.1)), (0, 0, 1) if r.random() < .6 else (0, 1, .2), r.uniform(.20, .36), r.uniform(.11, .18), J(G(*r.choice(((62, 104, 52), (78, 122, 58), (50, 88, 48), (104, 136, 66))))), r.uniform(.2, .6), 6, .3)
def daisy(x, z):
    for _ in range(240): a = r.uniform(-1, 1); leaf((x + .5 + a * .22, r.uniform(-.1, .1), z + r.uniform(0, .36)), (a * .8 + r.uniform(-.5, .5), r.uniform(-.7, .3), 1), (0, 1, .1), r.uniform(.10, .2), .032, J(G(*r.choice(((72, 112, 54), (88, 126, 62))))), .35, 4)
    for _ in range(26):
        a = r.uniform(-1, 1); p = np.array((x + .5 + a * .2, 0, z + .1)); q = np.array((x + .5 + a * .42, -.12 + r.uniform(-.05, .05), z + r.uniform(.48, .92) - .15 * a * a)); stem([p, q], .003, G(92, 122, 62)); w = r.choice(((244, 240, 230), (244, 240, 230), (236, 176, 60), (214, 96, 118)))
        for i in range(14): u = 2 * pi_ * i / 14 + r.random() * .1; leaf(q, (math.cos(u), -.25, math.sin(u) * .8), (0, -1, .3), .046, .020, J(G(*w), .08), .15, 3, .1)
        for i in range(10): u = 2 * pi_ * i / 10; leaf(q + (0, -.012, 0), (math.cos(u), -.3, math.sin(u)), (0, -1, 0), .013, .012, J(G(214, 164, 40)), 0, 2)
def ivy(x, z):
    for _ in range(13):
        a = r.uniform(.12, .88); q = np.array((x + a, 0, z + .99)); k = r.randint(6, 16)
        for i in range(k):
            n = q + np.array((r.uniform(-.035, .035), r.uniform(-.02, .02), -.055)); stem([q, n], .0025, G(86, 78, 50)); q = n
            for _2 in range(3): u = r.uniform(-1.2, 1.2); c = J(G(*r.choice(((56, 96, 50), (72, 112, 58), (44, 78, 46), (120, 138, 82))))); [leaf(q + (u * .02, -.03, 0), (u + o, -.4, -.8), (0, -1, .1), .060, .030, c, .2, 3, .2) for o in (-.75, 0, .75)]
def shrub(x, z):
    for _ in range(1500):
        u = r.random() * 2 * pi_; rr = .46 * math.sqrt(r.random()) * (.86 + .14 * math.sin(u * 5 + 1)); y = r.uniform(-.3, .05); c = np.array((x + .5 + rr * math.cos(u), y, z + .5 + rr * math.sin(u))); sh = .55 + .45 * (y + .3) / .35; leaf(c, (math.cos(u) + r.uniform(-.9, .9), r.uniform(-1, .2), math.sin(u) + r.uniform(-.6, 1)), (0, -1, .3), r.uniform(.035, .06), .028, [q * (1.45 - sh * .7) for q in J(G(*r.choice(((58, 92, 46), (74, 110, 52), (48, 80, 42), (106, 132, 66)))))], .2, 3)
def tree(x, z, pal, seed):
    stem([(x + .5, .1, z), (x + .49, .1, z + .3), (x + .51, .1, z + .6)], .016, G(84, 70, 56)); bl = [(r.uniform(-.24, .24), r.uniform(.38, .82), r.uniform(.11, .19)) for _ in range(13)]
    for bx, bz, br in bl:
        for _ in range(300): u = r.random() * 2 * pi_; v = math.acos(r.uniform(-1, 1)); n = np.array((math.sin(v) * math.cos(u), -abs(math.sin(v) * math.sin(u)), math.cos(v))); c = np.array((x + .5 + bx, 0, z + bz)) + n * br * r.uniform(.7, 1.05); sh = .55 + .5 * max(0, n[2]); leaf(c, n + np.array([r.uniform(-.8, .8) for _ in range(3)]), (0, -1, .3), r.uniform(.022, .036), .02, [q * sh for q in J(G(*r.choice(pal)))], .2, 2)
lay = dict(grass=(0, 0), lavender=(1, 0), broad=(2, 0), daisy=(0, 1), ivy=(1, 1), shrub=(2, 1), tree_a=(0, 2), tree_b=(1, 2), tree_c=(2, 2))
for k, (i, j) in lay.items():
    x, z = cell(i, j)
    if k.startswith("tree"): tree(x, z, {"a": ((70, 98, 48), (86, 114, 56), (58, 84, 44)), "b": ((96, 120, 62), (112, 132, 70), (80, 104, 54)), "c": ((60, 88, 52), (74, 100, 60), (50, 74, 44))}[k[-1]], i)
    else: globals()[k](x, z)
me = bpy.data.meshes.new("p"); me.from_pydata([tuple(v) for v in V], [], F); at = me.color_attributes.new("Col", 'FLOAT_COLOR', 'POINT'); at.data.foreach_set("color", [q for c in C for q in (*c, 1)]); me.polygons.foreach_set("use_smooth", [True] * len(F)); me.update()
ob = bpy.data.objects.new("p", me); bpy.context.scene.collection.objects.link(ob); sc = bpy.context.scene; print("faces", len(F))
def mat(normal):
    m = bpy.data.materials.new("m"); m.use_nodes = True; nt = m.node_tree; nt.nodes.clear(); o = nt.nodes.new("ShaderNodeOutputMaterial"); e = nt.nodes.new("ShaderNodeEmission"); nt.links.new(e.outputs[0], o.inputs[0])
    if normal: g = nt.nodes.new("ShaderNodeNewGeometry"); a = nt.nodes.new("ShaderNodeVectorMath"); a.operation = 'MULTIPLY_ADD'; a.inputs[1].default_value = (.5,) * 3; a.inputs[2].default_value = (.5,) * 3; nt.links.new(g.outputs["Normal"], a.inputs[0]); nt.links.new(a.outputs[0], e.inputs[0])
    else: c = nt.nodes.new("ShaderNodeAttribute"); c.attribute_name = "Col"; ao = nt.nodes.new("ShaderNodeAmbientOcclusion"); ao.inputs["Distance"].default_value = .10; ao.samples = 4; nt.links.new(c.outputs["Color"], ao.inputs["Color"]); nt.links.new(ao.outputs["Color"], e.inputs[0])
    return m
cam = bpy.data.cameras.new("c"); cam.type = 'ORTHO'; cam.ortho_scale = 3.0; co = bpy.data.objects.new("c", cam); co.location = (1.5, -5, -.5); co.rotation_euler = (pi_ / 2, 0, 0); sc.collection.objects.link(co); sc.camera = co
sc.render.engine = 'CYCLES'; sc.cycles.use_denoising = False; sc.cycles.max_bounces = 0; sc.render.film_transparent = True; sc.render.resolution_x = sc.render.resolution_y = 2048; sc.render.image_settings.file_format = 'PNG'; sc.render.image_settings.color_mode = 'RGBA'; sc.render.image_settings.color_depth = '16'; sc.view_settings.view_transform = 'Standard'; sc.render.threads_mode = 'FIXED'; sc.render.threads = 2
out = []
for nm, n, sp in (("col", False, 24), ("nrm", True, 8)):
    me.materials.clear(); me.materials.append(mat(n)); sc.cycles.samples = sp; sc.view_settings.view_transform = 'Raw' if n else 'Standard'; sc.render.filepath = f"{TMP}/plants_{nm}.png"; bpy.ops.render.render(write_still=True); out.append(cv2.imread(sc.render.filepath, cv2.IMREAD_UNCHANGED).astype(np.float32) / 65535)
c, n = out; a = c[..., 3]; rgb_ = c[..., 2::-1]
def bleed(x, w):                                                 # spread colour under the transparent area
    o = x * (w > .6)[..., None]; m = (w > .6).astype(np.float32); acc, am = o.copy(), m.copy()
    for s in (2, 5, 12, 30, 90): b, bm = cv2.GaussianBlur(o, (0, 0), s), cv2.GaussianBlur(m, (0, 0), s); t = (am < .5) & (bm > 1e-3); acc[t] = b[t] / bm[t][:, None]; am[t] = 1
    return acc
col = bleed(rgb_, a); N_ = bleed(n[..., 2::-1], a) * 2 - 1       # world: x right, y away, z up -> tangent
nz = np.abs(N_[..., 1]); T_ = np.stack([N_[..., 0], N_[..., 2], np.maximum(nz, .35)], -1); flip = (N_[..., 1] > 0); T_[flip, :2] *= -1; T_ /= np.linalg.norm(T_, axis=-1, keepdims=True); T_[a < .05] = (0, 0, 1)
wr = lambda f, x: cv2.imwrite(TEXR + "/" + f, (np.clip(x, 0, 1) * 255 + .5).astype(np.uint8))
l_ = col ** 2.2; col = np.clip(l_ * (1 + .9 * np.exp(-l_.mean(-1, keepdims=True) / .08)), 0, .8) ** (1 / 2.2)   # leaves lie above albedo 0.04
wr("rt_plants_color.png", np.concatenate([col[..., ::-1], a[..., None]], -1)); wr("rt_plants_normal.png", (T_ * .5 + .5)[..., ::-1]); wr("rt_plants_orm.jpg", np.stack([np.zeros_like(a), np.full_like(a, .62), np.ones_like(a)], -1))
m = json.load(open(TEXR + "/sets.json")); m["rt_plants"] = dict(color="rt_plants_color.png", normal="rt_plants_normal.png", orm="rt_plants_orm.jpg", uv_m=2., uv_y=2.); json.dump(m, open(TEXR + "/sets.json", "w"), indent=1)
q = 2 / 3; e = .004; json.dump({k: [i * q + e, j * q + e, (i + 1) * q - e, (j + 1) * q - e] for k, (i, j) in lay.items()}, open(TEXR + "/plants.json", "w"))
