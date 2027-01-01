"""One-handed arming sword -> assets/models/sword.glb + sword.blend.
Origin = centre of the grip, blade along +Z, cutting edges +-Y, flats +-X, crossguard along +-Y.
Layout along Z (m): pommel -0.125..-0.075 | grip -0.075..0.075 (radius 0.016 x 0.0138) | guard 0.075..0.097 |
blade 0.097..0.917 (0.82 long, 0.05 wide, 0.008 thick). Scabbard mouth sits at z = +0.12 when sheathed."""
import bpy, os, sys, math
from mathutils import Vector, Matrix
_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
from meshkit import X, Y, Z, PI, rad, lerp, linspace, interp, Part, ell, loft, sweep, sec_circle, sec_rect, ellipsoid, rivet, rbox, basis
import weaponkit

MATS = [("Sword_Steel", "steel", (0.52, 0.53, 0.56), 0.20),
        ("Sword_Leather", "leather", (0.060, 0.034, 0.024), None),
        ("Sword_Brass", "brass", (0.50, 0.34, 0.13), 0.28)]
BLADE_Z0 = 0.097
BLADE = [  # s, half width, half thickness, shoulder k, fuller half width, fuller depth
    (0.000, 0.0235, 0.0040, 0.93, 0.0060, 0.0000), (0.045, 0.0235, 0.0040, 0.93, 0.0060, 0.0000),
    (0.056, 0.0250, 0.0040, 0.50, 0.0062, 0.0004), (0.080, 0.0250, 0.0040, 0.46, 0.0062, 0.0022),
    (0.300, 0.0228, 0.0036, 0.45, 0.0056, 0.0020), (0.520, 0.0198, 0.0031, 0.45, 0.0048, 0.0015),
    (0.585, 0.0187, 0.0030, 0.42, 0.0030, 0.0000), (0.700, 0.0160, 0.0026, 0.35, 0.0020, 0.0000),
    (0.770, 0.0122, 0.0022, 0.30, 0.0012, 0.0000), (0.805, 0.0066, 0.0017, 0.25, 0.0006, 0.0000),
    (0.820, 0.0004, 0.0004, 0.20, 0.0001, 0.0000)]


def build_parts():
    P = []
    st = [0, 0.045, 0.050, 0.056, 0.066, 0.080, 0.19, 0.30, 0.41, 0.52, 0.555, 0.585, 0.64, 0.70, 0.74, 0.77, 0.79, 0.805, 0.814, 0.82]
    P.append((weaponkit.blade_loft(BLADE_Z0, BLADE, st), "Sword_Steel"))
    # maker's punch marks on the ricasso
    dots = Part()
    for sg in (1, -1):
        for y, z in ((0, 0.118), (-0.008, 0.128), (0.008, 0.128), (0, 0.138)):
            dots.add(rivet((sg * 0.0040, y, z), X * sg, 0.0022, 0.0009, 6))
    P.append((dots, "Sword_Brass"))
    # crossguard: swelling centre block, waisted arms curving towards the blade, flared finials
    GT = [(-1.0, 0.0050, 0.0050), (-0.985, 0.0088, 0.0088), (-0.93, 0.0102, 0.0100), (-0.86, 0.0082, 0.0084), (-0.78, 0.0066, 0.0070),
          (-0.5, 0.0072, 0.0076), (-0.24, 0.0090, 0.0092), (-0.17, 0.0126, 0.0108), (0.0, 0.0138, 0.0112)]
    GT = GT + [(-s, a, b) for s, a, b in reversed(GT[:-1])]
    rings = []
    for s in [-1.0, -0.985, -0.96, -0.93, -0.895, -0.86, -0.78, -0.64, -0.5, -0.37, -0.24, -0.20, -0.17, -0.08, 0.0]:
        pass
    ss_ = [-1.0, -0.985, -0.96, -0.93, -0.895, -0.86, -0.78, -0.64, -0.5, -0.37, -0.24, -0.20, -0.17, -0.08]
    ss_ = ss_ + [0.0] + [-s for s in reversed(ss_)]
    for s in ss_:
        a, b = interp(GT, s)
        rings.append(ell((0, s * 0.098, 0.086 + 0.013 * abs(s) ** 2.2), a, b, 12, X, Z, 3.0))
    P.append((loft(rings), "Sword_Steel"))
    # langets / ecusson on both flats + engraved lines
    for sg in (1, -1):
        P.append((rbox((sg * 0.0118, 0, 0.0895), (0.030, 0.030, 0.008), Matrix(((0, 0, sg), (1, 0, 0), (0, 1, 0))).transposed().transposed(), r=0.008, bev=0.003), "Sword_Steel"))
    eng = Part()
    for sg in (1, -1):
        eng.add(rivet((sg * 0.0155, 0, 0.0895), X * sg, 0.0055, 0.003, 8))
        for yy in (-0.045, 0.045):
            eng.add(rivet((sg * 0.0073, yy, 0.0895), X * sg, 0.0028, 0.0016, 6))
    P.append((eng, "Sword_Brass"))
    # rain guard (leather chappe) hugging the blade base: it plugs the scabbard mouth
    P.append((loft([ell((0, 0, z), a, b, 12, X, Y, 4.0) for z, a, b in ((0.094, 0.0058, 0.0262), (0.100, 0.0060, 0.0268), (0.122, 0.0058, 0.0262), (0.1265, 0.0048, 0.0250))]), "Sword_Leather"))
    # grip: leather cord wrap (ridges), slightly barrelled, oval section 0.016 (Y) x 0.0138 (X)
    rings = []
    k = 0
    for z in linspace(-0.068, 0.068, 35):
        br = 1.0 - 0.09 * (z / 0.068) ** 2
        rg = 1.0 if k % 2 == 0 else 0.925
        rings.append(ell((0, 0, z), 0.0138 * br * rg, 0.0160 * br * rg, 14, X, Y))
        k += 1
    P.append((loft(rings), "Sword_Leather"))
    fer = Part()
    for z0, z1 in ((-0.0755, -0.066), (0.066, 0.0755), (-0.004, 0.004)):
        m = 0.93 if abs(z0) > 0.01 else 1.03
        fer.add(loft([ell((0, 0, z), 0.0138 * m + o, 0.0160 * m + o, 14, X, Y) for z, o in ((z0, 0.0004), (z0 + 0.0015, 0.0022), (z1 - 0.0015, 0.0022), (z1, 0.0004))]))
    P.append((fer, "Sword_Brass"))
    # wheel pommel with raised bosses and peen block
    pm = ellipsoid((0, 0, -0.099), (0.0245, 0.0255, 0.0135), 16, 8, Matrix(((0, 0, 1), (0, 1, 0), (1, 0, 0))))
    P.append((pm, "Sword_Steel"))
    for sg in (1, -1):
        P.append((ellipsoid((sg * 0.0120, 0, -0.099), (0.0125, 0.0125, 0.0045), 12, 4, basis(X * sg, Z)), "Sword_Brass"))
        cr = Part()
        cr.add(rbox((sg * 0.0162, 0, -0.099), (0.003, 0.014, 0.0022), basis(X * sg, Z), r=0.001, bev=0.0008, k=2))
        cr.add(rbox((sg * 0.0162, 0, -0.099), (0.014, 0.003, 0.0022), basis(X * sg, Z), r=0.001, bev=0.0008, k=2))
        P.append((cr, "Sword_Steel"))
    P.append((loft([ell((0, 0, z), a, a, 8, X, Y) for z, a in ((-0.1215, 0.0062), (-0.1275, 0.0058), (-0.1295, 0.0040))]), "Sword_Steel"))
    P.append((loft([ell((0, 0, z), 0.0105, 0.0125, 12, X, Y) for z in (-0.080, -0.0735)]), "Sword_Steel"))
    return P


def _renders(obj):
    import render_util
    d = os.path.join(_HERE, "renders", "char")
    bpy.context.scene.view_settings.exposure = 0.6
    render_util.render_from(os.path.join(d, "sword_flat.png"), (2.6, 0.0, 0.40), (0, 0, 0.40), lens=45, res=(720, 540), samples=12)
    render_util.render_from(os.path.join(d, "sword_hilt.png"), (0.42, -0.30, 0.10), (0, 0, 0.00), lens=50, res=(720, 540), samples=12)
    render_util.render_from(os.path.join(d, "sword_edge.png"), (0.12, -0.5, -0.02), (0, 0, 0.05), lens=50, res=(720, 540), samples=12)
    bpy.context.scene.view_settings.exposure = 0.0


def make(rebake=True, renders=True):
    return weaponkit.finish("Sword", build_parts(), MATS, "sword", 2048, rebake, _renders if renders else None)


if __name__ == "__main__":
    bpy.ops.wm.read_factory_settings(use_empty=True)
    make()
