"""Prepares the world models for scripts/world/surface_depth.gd. Safe to run repeatedly, before share_textures.py:
- materials listed in assets/textures/surfaces.json lose their textures (the game gives them the big shared ones)
- every flat rectangular face gets its position and half size in metres (second and third UV channel), for worn edges."""
import glob, json, os, struct
import numpy as np
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets")
NAMES = set(json.load(open(os.path.join(ROOT, "textures", "surfaces.json")))["materials"])
TYPE = {5121: np.uint8, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}; WIDTH = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}


def rectangles(P, N, T):
    """centre position and half size for the vertices of flat rectangular faces, 0 elsewhere"""
    pos, half = np.zeros((len(P), 2), np.float32), np.zeros((len(P), 2), np.float32); par = np.arange(len(P))
    def find(a):
        while par[a] != a: par[a] = par[par[a]]; a = par[a]
        return a
    for a, b, c in T: par[find(a)] = find(c); par[find(b)] = find(c)
    root = np.array([find(i) for i in range(len(P))]); tr = root[T[:, 0]]; area = np.linalg.norm(np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]]), axis=1) / 2
    for r in np.unique(tr):
        i = np.where(root == r)[0]; n = N[i].mean(0); n /= np.linalg.norm(n) + 1e-12
        if (N[i] @ n).min() < .9995: continue
        t = T[tr == r]; e = np.concatenate([P[t[:, k - 1]] - P[t[:, k]] for k in range(3)]); A = area[tr == r].sum()
        for x in e[np.argsort(-np.linalg.norm(e, axis=1))][:6]:       # the diagonal is among them: try until it fits
            x = x / (np.linalg.norm(x) + 1e-12); q = np.stack([P[i] @ x, P[i] @ np.cross(n, x)], 1); lo, hi = q.min(0), q.max(0); s = hi - lo
            if s.min() > 1e-5 and abs(s[0] * s[1] - A) < .01 * A: pos[i] = q - (lo + hi) / 2; half[i] = s / 2; break
    return pos, half


if __name__ == "__main__":
    for path in sorted(glob.glob(os.path.join(ROOT, "models", "**", "*.glb"), recursive=True)):
        d = open(path, "rb").read(); n = struct.unpack("<I", d[12:16])[0]; j = json.loads(d[20:20 + n]); b = bytearray(d[28 + n:]); mats = j.get("materials", []); dirty = False; faces = 0
        mine = {i for i, m in enumerate(mats) if m["name"] in NAMES}
        if not mine: continue
        for i in mine:
            p = mats[i].get("pbrMetallicRoughness", {})
            for o, k in ((p, "baseColorTexture"), (p, "metallicRoughnessTexture"), (mats[i], "normalTexture"), (mats[i], "occlusionTexture")): dirty |= o.pop(k, None) is not None
        def read(a):
            a = j["accessors"][a]; v = j["bufferViews"][a["bufferView"]]; w = WIDTH[a["type"]]; t = np.dtype(TYPE[a["componentType"]]); o = v.get("byteOffset", 0) + a.get("byteOffset", 0); assert v.get("byteStride", w * t.itemsize) == w * t.itemsize
            return np.frombuffer(bytes(b[o:o + a["count"] * w * t.itemsize]), t).reshape(-1, w)
        def write(x):
            b.extend(b"\0" * (-len(b) % 4)); j["bufferViews"].append({"buffer": 0, "byteOffset": len(b), "byteLength": x.nbytes, "target": 34962}); b.extend(x.astype("<f4").tobytes()); j["accessors"].append({"bufferView": len(j["bufferViews"]) - 1, "componentType": 5126, "count": len(x), "type": "VEC2"}); return len(j["accessors"]) - 1
        for m in j["meshes"]:
            for p in m["primitives"]:
                if p.get("material") not in mine or "TEXCOORD_2" in p["attributes"]: continue
                at = p["attributes"]; pos, half = rectangles(read(at["POSITION"]).astype(float), read(at["NORMAL"]).astype(float), read(p["indices"]).astype(int).reshape(-1, 3)); at["TEXCOORD_1"] = write(pos); at["TEXCOORD_2"] = write(half); faces += int((half[:, 0] > 0).sum()); dirty = True
        if not dirty: continue
        b.extend(b"\0" * (-len(b) % 4))
        used = {t["index"] for m in mats for t in [m.get(k) for k in ("normalTexture", "occlusionTexture", "emissiveTexture")] + [m.get("pbrMetallicRoughness", {}).get(k) for k in ("baseColorTexture", "metallicRoughnessTexture")] if t}
        if "textures" in j:                                     # drop the pictures that nobody needs any more; share_textures.py removes the files
            keep = sorted(used); tx = [j["textures"][i] for i in keep]; src = sorted({t["source"] for t in tx}); im = [j["images"][i] for i in src]
            for t in tx: t["source"] = src.index(t["source"])
            for m in mats:
                for o, ks in ((m, ("normalTexture", "occlusionTexture", "emissiveTexture")), (m.get("pbrMetallicRoughness", {}), ("baseColorTexture", "metallicRoughnessTexture"))):
                    for k in ks:
                        if k in o: o[k]["index"] = keep.index(o[k]["index"])
            if tx: j["textures"], j["images"] = tx, im
            else: [j.pop(k, None) for k in ("textures", "images", "samplers")]
        j["buffers"] = [{"byteLength": len(b)}]; s = json.dumps(j, separators=(",", ":")).encode(); s += b" " * (-len(s) % 4)
        with open(path + ".tmp", "wb") as f: f.write(struct.pack("<4sII", b"glTF", 2, 28 + len(s) + len(b)) + struct.pack("<I4s", len(s), b"JSON") + s + struct.pack("<I4s", len(b), b"BIN\0") + b)
        os.replace(path + ".tmp", path); print(os.path.basename(path), len(d) // 1024, "->", os.path.getsize(path) // 1024, "KB,", faces, "corners of rectangular faces")
