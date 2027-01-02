"""Rooftop sky: Poly Haven 'Kloofendal 48d Partly Cloudy (Pure Sky)' 8k HDR (CC0) -> assets/sky/rooftop_sky.hdr (6k). Sun disc removed from the map
(the DirectionalLight supplies it), lower half replaced by horizon haze. Measures sun direction/colour -> sky.json.
usage: python3 -I roof_sky.py <source.hdr>"""
import os, sys, json, math
os.environ["OPENCV_IO_ENABLE_OPENEXR"] = "1"
import numpy as np, cv2
OUT = "/home/claude/game/assets/sky"
src = cv2.imread(sys.argv[1], cv2.IMREAD_UNCHANGED)[..., :3].astype(np.float32)[..., ::-1]
W2, H2 = 6144, 3072                                               # game size: 17 px per degree, finer than a 1080p screen pixel at 75 deg fov
out = cv2.resize(src, (W2, H2), interpolation=cv2.INTER_AREA); src = cv2.resize(src, (4096, 2048), interpolation=cv2.INTER_AREA)   # area means keep the energy; measure on 4k (memory)
H, W = src.shape[:2]
lum = lambda a: a @ np.array([0.2126, 0.7152, 0.0722], np.float32)
L = lum(src)
iy, ix = np.unravel_index(np.argmax(cv2.GaussianBlur(L, (0, 0), 3)), L.shape)
yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
th = (yy + .5) / H * np.pi; ph = (xx + .5) / W * 2 * np.pi
# Godot PanoramaSky: u = atan2(dir.x, -dir.z)/2pi (wrapped, u = 0 is -Z; checked with a render), v = acos(dir.y)/pi
a = ph
D = np.stack([np.sin(th) * np.sin(a), np.cos(th), -np.sin(th) * np.cos(a)], -1)
s0 = D[iy, ix]; ang = np.degrees(np.arccos(np.clip(D @ s0, -1, 1)))
m = (ang < 1.5) & (L > L.max() * .02)
sd = (D[m] * L[m][:, None]).sum(0); sd /= np.linalg.norm(sd)
ang = np.degrees(np.arccos(np.clip(D @ sd, -1, 1)))
dom = np.sin(th) * (np.pi / H) * (2 * np.pi / W)
ring = (ang > 4) & (ang < 6); bg = np.median(src[ring], 0)
E = ((src - bg) * (dom * (ang < 3))[..., None]).sum((0, 1))
up = np.clip(D[..., 1], 0, None); hemi = yy < H // 2
Esky = (np.where((ang < 3)[..., None], bg, src) * (dom * up * hemi)[..., None]).sum((0, 1))
print("sun px", ix, iy, "max", L.max(), "dir", sd, "elev", math.degrees(math.asin(sd[1])), "E sun", E, "E sky horiz", Esky)
# --- replace the clipped sun disc by its bright surroundings (keeps a soft glow, no fireflies in reflections)
cap = float(np.percentile(L[(ang > 2.0) & (ang < 3.5)], 90)) * 1.6
CAP = 9.0                                                        # soft shoulder for every highlight: no sparkles in reflections
yy2, xx2 = np.mgrid[0:H2, 0:W2].astype(np.float32); t2, p2 = (yy2 + .5) / H2 * np.pi, (xx2 + .5) / W2 * 2 * np.pi; cs = np.sin(t2) * np.sin(p2) * sd[0] + np.cos(t2) * sd[1] - np.sin(t2) * np.cos(p2) * sd[2]; del yy2, xx2, t2, p2
l2 = lum(out); k = np.where(cs > math.cos(math.radians(12)), np.minimum(1, cap / np.maximum(l2, 1e-6)), 1); out *= k[..., None].astype(np.float32); l2 = l2 * k; del cs, k
out *= (np.where(l2 > CAP * .5, CAP * (1 - .5 * np.exp(-(l2 / CAP - .5) * 2)), l2) / np.maximum(l2, 1e-6)).astype(np.float32)[..., None]; del l2
# --- lower half: horizon haze (own city and street stand in front of it)
hz = H2 // 2; band = out[hz - int(H2 * 2.5 / 180):hz]
HAZE = np.array([.60, .67, .775], np.float32)                              # bright aerial haze, same hue as the fog of the level
for y in range(0, hz):
    e = (hz - y - .5) / H2 * 180; t = .80 * math.exp(-(e / 4.2) ** 1.35); out[y] = out[y] * (1 - t) + HAZE * t
band = out[hz - int(H2 * 2.5 / 180):hz]
row = cv2.GaussianBlur(np.tile(band.mean(0)[None], (1, 3, 1)), (0, 0), 90)[:, W2:2 * W2][0]
mean = row.mean(0); gy = np.array([.2126, .7152, .0722])
ground = (mean @ gy) * np.array([.62, .665, .72])
for y in range(hz - int(H2 * 1.5 / 180), H2):
    e = (y + .5 - hz) / H2 * 180                                     # degrees below the horizon
    if e < 0:
        t = 1 + e / 1.5; t = t * t * (3 - 2 * t); out[y] = out[y] * (1 - t) + row * t
    else:
        t = min(1, e / 25); t = t * t * (3 - 2 * t); c = row * (1 - min(1, e / 12)) + mean * min(1, e / 12)
        out[y] = c * (1 - t) + ground * t
cv2.imwrite(OUT + "/rooftop_sky.hdr", out[..., ::-1])
sc = E / E.max()
def hexc(c):
    c = np.clip(c / max(c.max(), 1e-6), 0, 1); s = np.where(c <= .0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - .055); return "#%02x%02x%02x" % tuple(int(round(v * 255)) for v in s)
d = -sd                                                               # light travel direction
yaw = math.degrees(math.atan2(-d[0], -d[2])); pitch = math.degrees(math.asin(d[1]))
json.dump(dict(source="Kloofendal 48d Partly Cloudy (Pure Sky), Poly Haven, Greg Zaal / Jarod Guest, CC0 1.0", resolution=[W2, H2],
    sun=dict(direction_to_sun=[round(float(v), 5) for v in sd], elevation_deg=round(math.degrees(math.asin(sd[1])), 2), directional_light_rotation_deg=[round(pitch, 2), round(yaw, 2), 0],
             color_linear=[round(float(v), 4) for v in sc], color_srgb=hexc(E), irradiance_linear=[round(float(v), 3) for v in E], angular_size_deg=0.53,
             light_energy_physical=round(float(E.mean()/np.pi),2), suggested_light_energy=2.0, note="sun disc is removed from the map; the DirectionalLight3D supplies it. Sky shader rotation must stay 0 for this direction"),
    sky=dict(irradiance_on_ground_linear=[round(float(v), 3) for v in Esky], sun_to_sky_ratio=round(float(E.mean() * sd[1] / Esky.mean()), 2),
             horizon_color_linear=[round(float(v), 4) for v in mean], horizon_color_srgb_normalised=hexc(mean), ground_haze_linear=[round(float(v), 4) for v in ground])),
    open(OUT + "/sky.json", "w"), indent=1)
tm = np.clip(out * 1.0, 0, None); tm = (tm * (2.51 * tm + .03)) / (tm * (2.43 * tm + .59) + .14)
png = (np.clip(tm, 0, 1) ** (1 / 2.2) * 255).astype(np.uint8)[..., ::-1]
cv2.imwrite("/tmp/roofprops/sky_full.png", cv2.resize(png, (1600, 800), interpolation=cv2.INTER_AREA))
cv2.imwrite("/tmp/roofprops/sky_crop.png", png[int(H2 * .2):int(H2 * .2) + 800, 0:1400])
