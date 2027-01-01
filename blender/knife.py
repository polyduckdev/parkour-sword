"""Fighting knife -> assets/models/knife.glb + knife.blend.
Same convention as the sword: origin = centre of the grip, blade along +Z, edges +-Y (main cutting edge -Y = the leading edge
when attached to Weapon.R, spine with a sharpened clip towards the tip +Y), flats +-X. Total 0.32 m: pommel -0.070..-0.050 | grip -0.050..0.050
(radius 0.016 x 0.013) | guard 0.050..0.062 | blade 0.062..0.252 (0.19 m)."""
import bpy, os, sys, math
from mathutils import Vector, Matrix
_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
from meshkit import X, Y, Z, PI, rad, lerp, linspace, interp, Part, ell, loft, sweep, sec_circle, ellipsoid, rivet, rbox, basis
import weaponkit

MATS = [("Knife_Steel", "steel", (0.50, 0.51, 0.54), 0.22),
        ("Knife_Leather", "leather", (0.070, 0.040, 0.026), None),
        ("Knife_Brass", "brass", (0.50, 0.34, 0.13), 0.28)]
Z0 = 0.062
PROFILE = [  # s, edge y, spine y, half thickness at the spine
    (0.000, 0.0150, -0.0150, 0.0024), (0.012, 0.0165, -0.0150, 0.0024), (0.060, 0.0170, -0.0150, 0.0023),
    (0.110, 0.0160, -0.0148, 0.0021), (0.140, 0.0135, -0.0125, 0.0019), (0.165, 0.0095, -0.0075, 0.0016),
    (0.180, 0.0055, -0.0030, 0.0012), (0.190, 0.0012, 0.0008, 0.0004)]


def build_parts():
    P = []
    rings = []
    for s in (0, 0.006, 0.012, 0.03, 0.06, 0.085, 0.11, 0.125, 0.14, 0.153, 0.165, 0.174, 0.180, 0.186, 0.190):
        ye, ys, t = interp(PROFILE, s)
        z = Z0 + s
        clip = 1.0 if s < 0.105 else max(0.12, 1.0 - (s - 0.105) / 0.05)      # spine thins into a false edge (clip point)
        w = ye - ys
        fd = 0.0011 * (1.0 if 0.012 < s < 0.118 else 0.0)                    # fuller below the spine
        pts = [(0, ye), (t * 0.85, ye - w * 0.42), (t, ys + w * 0.30), (t - fd, ys + w * 0.21), (t, ys + w * 0.12), (t * clip, ys),
               (-t * clip, ys), (-t, ys + w * 0.12), (-(t - fd), ys + w * 0.21), (-t, ys + w * 0.30), (-t * 0.85, ye - w * 0.42)]
        rings.append([Vector((x, y, z)) for x, y in pts])
    P.append((loft(rings), "Knife_Steel"))
    # jimping (thumb notches) on the spine near the guard
    jm = Part()
    for z in linspace(Z0 + 0.016, Z0 + 0.044, 6):
        jm.add(rbox((0, -0.0152, z), (0.0050, 0.0016, 0.0026), None, r=0.0006, bev=0.0005, k=2))
    P.append((jm, "Knife_Steel"))
    # guard: short S-shaped quillons, longer on the edge side
    GT = [(-0.024, 0.0040, 0.0036), (-0.022, 0.0058, 0.0052), (-0.016, 0.0050, 0.0048), (-0.008, 0.0078, 0.0058), (0.0, 0.0096, 0.0062),
          (0.010, 0.0078, 0.0058), (0.020, 0.0052, 0.0050), (0.029, 0.0062, 0.0056), (0.032, 0.0042, 0.0038)]
    rings = [ell((0, y, 0.056 + (0.004 * (y / 0.03) ** 2 if y > 0 else -0.003 * (y / 0.024) ** 2)), a, b, 10, X, Z, 2.6)
             for y, a, b in [(yy,) + tuple(interp(GT, yy)) for yy in (-0.024, -0.022, -0.019, -0.016, -0.012, -0.008, -0.004, 0.0, 0.005, 0.010, 0.015, 0.020, 0.025, 0.029, 0.032)]]
    P.append((loft(rings), "Knife_Brass"))
    # grip: contoured (finger swell) with cord wrap ridges, oval 0.016 x 0.013
    rings = []
    for i, z in enumerate(linspace(-0.046, 0.046, 27)):
        u = z / 0.046
        sw = 1.0 - 0.10 * u * u + 0.045 * math.cos(u * PI * 2.0) * 0.5
        rg = 1.0 if i % 2 == 0 else 0.93
        rings.append(ell((0, 0.0012 * math.sin(u * PI), z), 0.0130 * sw * rg, 0.0160 * sw * rg, 12, X, Y))
    P.append((loft(rings), "Knife_Leather"))
    fer = Part()
    for z0, z1 in ((-0.0505, -0.044), (0.044, 0.0505)):
        fer.add(loft([ell((0, 0, z), 0.0122 + o, 0.0150 + o, 12, X, Y) for z, o in ((z0, 0.0002), (z0 + 0.0012, 0.0018), (z1 - 0.0012, 0.0018), (z1, 0.0002))]))
    P.append((fer, "Knife_Brass"))
    rv = Part()
    for sg in (1, -1):
        for z in (-0.024, 0.024):
            rv.add(rivet((sg * 0.0126, 0, z), X * sg, 0.0030, 0.0016, 6))
    P.append((rv, "Knife_Brass"))
    # pommel: faceted skull-crusher cap with lanyard ring
    P.append((loft([ell((0, 0, z), a, b, 10, X, Y, 2.6) for z, a, b in ((-0.050, 0.0118, 0.0146), (-0.054, 0.0138, 0.0172), (-0.061, 0.0134, 0.0166), (-0.066, 0.0098, 0.0120), (-0.0695, 0.0046, 0.0056))]), "Knife_Steel"))
    ring = [Vector((0, 0.0075 * math.cos(t), -0.0745 + 0.0075 * math.sin(t))) for t in linspace(0, 2 * PI, 13)[:-1]]
    P.append((sweep(ring, sec_circle(0.0016, 6), normals=[X] * len(ring), closed=True), "Knife_Steel"))
    # main cutting edge must be the LEADING edge = bone +Z = weapon -Y  (weapon +Y maps to bone -Z)
    for part, _ in P:
        part.v = [Vector((p.x, -p.y, p.z)) for p in part.v]
        part.flip()
    return P


def _renders(obj):
    import render_util
    d = os.path.join(_HERE, "renders", "char")
    bpy.context.scene.view_settings.exposure = 0.6
    render_util.render_from(os.path.join(d, "knife_flat.png"), (0.48, -0.05, 0.10), (0, 0, 0.09), lens=50, res=(720, 540), samples=12)
    render_util.render_from(os.path.join(d, "knife_spine.png"), (0.16, -0.40, 0.02), (0, 0, 0.08), lens=50, res=(720, 540), samples=12)
    bpy.context.scene.view_settings.exposure = 0.0


def make(rebake=True, renders=True):
    return weaponkit.finish("Knife", build_parts(), MATS, "knife", 1024, rebake, _renders if renders else None)


if __name__ == "__main__":
    bpy.ops.wm.read_factory_settings(use_empty=True)
    make()
