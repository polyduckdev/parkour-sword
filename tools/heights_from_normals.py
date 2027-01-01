"""Height maps for the relief of the roof props, computed back from their normal maps (the sets of blender/roof_tex.py only ship
colour, normal and ORM). Writes assets/textures/roof/<set>_height.png (1 = surface, 0 = deepest) and the depth in metres into
sets.json. Run again after roof_tex.py, then tools/fix_texture_imports.py and the import."""
import json, os
import numpy as np
from PIL import Image
DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "textures", "roof")
SETS = ["rt_brick", "rt_wood", "rt_concrete", "rt_rusty", "rt_sack", "rt_soil", "rt_insul"]
SIZE = 1024

meta = json.load(open(os.path.join(DIR, "sets.json")))
for k in SETS:
    s = meta[k]; n = np.asarray(Image.open(os.path.join(DIR, s["normal"])).convert("RGB")).astype(np.float32) / 127.5 - 1
    h, w, _ = n.shape; z = np.maximum(n[..., 2], .2); gx = -n[..., 0] / z * s["uv_m"] / w; gy = n[..., 1] / z * s["uv_y"] / h     # metres per texel
    fx = np.fft.fftfreq(w) * 2j * np.pi; fy = (np.fft.fftfreq(h) * 2j * np.pi)[:, None]; d = abs(fx) ** 2 + abs(fy) ** 2; d[0, 0] = 1
    H = np.fft.ifft2((np.conj(fx) * np.fft.fft2(gx) + np.conj(fy) * np.fft.fft2(gy)) / d).real
    lo, hi = np.percentile(H, [.2, 99.8]); im = Image.fromarray((np.clip((H - lo) / (hi - lo), 0, 1) * 255 + .5).astype(np.uint8))
    im.resize((SIZE, SIZE), Image.BOX).save(os.path.join(DIR, f"{k}_height.png"), optimize=True); s["depth"] = round(float(hi - lo), 5)
    print(f"{k}: {(hi - lo) * 1000:.1f} mm")
json.dump(meta, open(os.path.join(DIR, "sets.json"), "w"), indent=1)
