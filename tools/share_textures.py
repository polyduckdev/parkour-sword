"""Models exported from Blender embed their own copy of every texture. This moves the images out of all glb files into
assets/textures/shared/ (one file per distinct image) and lets the models point to them. Safe to run repeatedly."""
import glob, hashlib, json, os, struct, sys
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets")
OUT = os.path.join(ROOT, "textures", "shared"); os.makedirs(OUT, exist_ok=True)
names = {}
for f in os.listdir(OUT):
    if not f.endswith(".import"): names[hashlib.md5(open(os.path.join(OUT, f), "rb").read()).hexdigest()] = f
for path in sorted(glob.glob(os.path.join(ROOT, "models", "**", "*.glb"), recursive=True)):
    d = open(path, "rb").read()
    n = struct.unpack("<I", d[12:16])[0]; j = json.loads(d[20:20 + n]); b = d[28 + n:]
    views = j.get("bufferViews", []); drop = set()
    for im in j.get("images", []):
        if "bufferView" not in im: continue
        v = views[im["bufferView"]]; o = v.get("byteOffset", 0); data = b[o:o + v["byteLength"]]
        h = hashlib.md5(data).hexdigest()
        if h not in names:
            ext = ".png" if data[:4] == b"\x89PNG" else ".jpg"
            base = "".join(c if c.isalnum() or c in "_-" else "_" for c in im.get("name", "img"))
            name = base + ext; k = 2
            while os.path.exists(os.path.join(OUT, name)): name = f"{base}_{k}{ext}"; k += 1
            open(os.path.join(OUT, name), "wb").write(data); names[h] = name
        drop.add(im.pop("bufferView")); im.pop("mimeType", None)
        im["uri"] = os.path.relpath(os.path.join(OUT, names[h]), os.path.dirname(path)).replace(os.sep, "/")
    if not drop: continue
    remap, nv, nb = {}, [], bytearray()
    for i, v in enumerate(views):
        if i in drop: continue
        o = v.get("byteOffset", 0); nb += b"\0" * (-len(nb) % 4); v = dict(v, byteOffset=len(nb))
        nb += b[o:o + v["byteLength"]]; remap[i] = len(nv); nv.append(v)
    def fix(x):
        if isinstance(x, dict):
            for k, y in x.items():
                if k == "bufferView": x[k] = remap[y]
                else: fix(y)
        elif isinstance(x, list):
            for y in x: fix(y)
    fix({k: v for k, v in j.items() if k != "bufferViews"})
    j["bufferViews"] = nv; nb += b"\0" * (-len(nb) % 4); j["buffers"] = [{"byteLength": len(nb)}]
    js = json.dumps(j, separators=(",", ":")).encode(); js += b" " * (-len(js) % 4)
    tmp = path + ".tmp"
    with open(tmp, "wb") as f:
        f.write(struct.pack("<4sII", b"glTF", 2, 28 + len(js) + len(nb)) + struct.pack("<I4s", len(js), b"JSON") + js + struct.pack("<I4s", len(nb), b"BIN\0") + nb)
    os.replace(tmp, path); print(os.path.basename(path), len(d) // 1024, "->", os.path.getsize(path) // 1024, "KB")
# remove shared images that no model uses any more
used = set()
for path in glob.glob(os.path.join(ROOT, "models", "**", "*.glb"), recursive=True):
    d = open(path, "rb").read(20 + struct.unpack("<I", open(path, "rb").read(16)[12:16])[0])[20:]
    used |= {os.path.basename(i["uri"]) for i in json.loads(d).get("images", []) if "uri" in i}
for f in os.listdir(OUT):
    if f.replace(".import", "") not in used: os.remove(os.path.join(OUT, f)); print("removed", f)
