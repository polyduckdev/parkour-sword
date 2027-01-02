"""Report for tests/material_shots.gd: python3 material_shots.py DIR. Per view: shimmer = mean and worst brightness change (0..255)
when the camera turns by a part of a pixel; dots = single pixels much darker than all their neighbours, per 100000 pixels."""
import glob, os, sys
import numpy as np
from PIL import Image
from scipy.ndimage import median_filter
D = sys.argv[1]; print(f"{'view':34} {'shimmer mean':>12} {'99.9 %':>7} {'dots':>6}")
for p in sorted(glob.glob(D + "/*_0.png")):
    L = np.stack([np.asarray(Image.open(p[:-5] + f"{k}.png").convert("L")).astype(np.float32) for k in range(4)])
    med = median_filter(L[0], 5); dots = (med - L[0] > 28) & (median_filter(L[0], 3) - L[0] > 22); ch = L.max(0) - L.min(0)
    edge = np.abs(np.gradient(median_filter(L[0], 5))[0]) + np.abs(np.gradient(median_filter(L[0], 5))[1]); flat = edge < 4
    print(f"{os.path.basename(p)[:-6]:34} {ch[flat].mean():12.2f} {np.percentile(ch[flat], 99.9):7.1f} {(dots & flat).sum() / flat.sum() * 1e5:6.1f}")
    Image.fromarray(np.clip(ch * 3, 0, 255).astype(np.uint8)).resize((640, 360)).save(p[:-6] + "_shimmer.jpg")
    Image.open(p).convert("RGB").save(p[:-6] + ".jpg", quality=93)
    for k in range(4): os.remove(p[:-5] + f"{k}.png")
